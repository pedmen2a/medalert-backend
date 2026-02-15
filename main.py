"""
MedAlert Backend API
FastAPI server para conectar frontend con PubMed y fuentes de guías clínicas
"""

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from typing import List, Optional
import requests
from datetime import datetime, timedelta
import xml.etree.ElementTree as ET
from pydantic import BaseModel
import json

app = FastAPI(
    title="MedAlert API",
    description="API para búsqueda de literatura médica y guías clínicas",
    version="2.0.0"
)

# Configurar CORS para permitir requests desde el frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # En producción, especifica tu dominio
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ============================================================================
# MODELOS DE DATOS
# ============================================================================

class PubMedArticle(BaseModel):
    pmid: str
    title: str
    journal: str
    year: int
    authors: str
    abstract: str
    doi: Optional[str] = None
    is_open_access: bool = False
    citation_count: int = 0
    tags: List[str] = []

class Guideline(BaseModel):
    id: str
    title: str
    organization: str
    year: int
    specialty: str
    description: str
    tags: List[str]
    link: str
    is_new: bool = False
    last_update: str

class SearchResponse(BaseModel):
    total_results: int
    results: List[PubMedArticle]
    query: str
    filters_applied: dict

# ============================================================================
# UTILIDADES - PUBMED API
# ============================================================================

PUBMED_BASE_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"

def search_pubmed_ids(query: str, max_results: int = 20, days_back: int = 180) -> List[str]:
    """
    Busca IDs de artículos en PubMed
    """
    try:
        # Calcular fecha límite
        date_limit = (datetime.now() - timedelta(days=days_back)).strftime("%Y/%m/%d")
        
        params = {
            'db': 'pubmed',
            'term': query,
            'retmax': max_results,
            'retmode': 'json',
            'sort': 'relevance',
            'mindate': date_limit,
            'datetype': 'pdat'
        }
        
        response = requests.get(f"{PUBMED_BASE_URL}/esearch.fcgi", params=params, timeout=10)
        response.raise_for_status()
        
        data = response.json()
        id_list = data.get('esearchresult', {}).get('idlist', [])
        
        return id_list
        
    except Exception as e:
        print(f"Error buscando en PubMed: {e}")
        return []

def fetch_pubmed_details(pmids: List[str]) -> List[PubMedArticle]:
    """
    Obtiene detalles completos de artículos por sus PMIDs
    """
    if not pmids:
        return []
    
    try:
        params = {
            'db': 'pubmed',
            'id': ','.join(pmids),
            'retmode': 'xml',
            'rettype': 'abstract'
        }
        
        response = requests.get(f"{PUBMED_BASE_URL}/efetch.fcgi", params=params, timeout=15)
        response.raise_for_status()
        
        # Parsear XML
        root = ET.fromstring(response.content)
        articles = []
        
        for article_elem in root.findall('.//PubmedArticle'):
            try:
                # Extraer PMID
                pmid = article_elem.find('.//PMID').text
                
                # Extraer título
                title_elem = article_elem.find('.//ArticleTitle')
                title = ''.join(title_elem.itertext()) if title_elem is not None else "Sin título"
                
                # Extraer journal
                journal_elem = article_elem.find('.//Journal/Title')
                journal = journal_elem.text if journal_elem is not None else "N/A"
                
                # Extraer año
                year_elem = article_elem.find('.//PubDate/Year')
                year = int(year_elem.text) if year_elem is not None else datetime.now().year
                
                # Extraer autores
                authors_list = []
                for author in article_elem.findall('.//Author'):
                    lastname = author.find('LastName')
                    initials = author.find('Initials')
                    if lastname is not None:
                        name = lastname.text
                        if initials is not None:
                            name += f" {initials.text}"
                        authors_list.append(name)
                
                authors = ", ".join(authors_list[:3])
                if len(authors_list) > 3:
                    authors += ", et al."
                if not authors:
                    authors = "N/A"
                
                # Extraer abstract
                abstract_elem = article_elem.find('.//AbstractText')
                abstract = ''.join(abstract_elem.itertext()) if abstract_elem is not None else "Abstract no disponible"
                
                # Extraer DOI
                doi = None
                for article_id in article_elem.findall('.//ArticleId'):
                    if article_id.get('IdType') == 'doi':
                        doi = article_id.text
                        break
                
                # Detectar Open Access (simplificado - buscar en PMC)
                is_open_access = False
                for article_id in article_elem.findall('.//ArticleId'):
                    if article_id.get('IdType') == 'pmc':
                        is_open_access = True
                        break
                
                # Extraer tipo de publicación para tags
                tags = []
                pub_types = article_elem.findall('.//PublicationType')
                for pub_type in pub_types:
                    tag_text = pub_type.text
                    if tag_text:
                        # Simplificar nombres
                        if 'Randomized Controlled Trial' in tag_text:
                            tags.append('RCT')
                        elif 'Meta-Analysis' in tag_text:
                            tags.append('Meta-análisis')
                        elif 'Systematic Review' in tag_text:
                            tags.append('Revisión Sistemática')
                        elif 'Clinical Trial' in tag_text:
                            tags.append('Ensayo Clínico')
                
                if not tags:
                    tags = ['Artículo']
                
                article = PubMedArticle(
                    pmid=pmid,
                    title=title,
                    journal=journal,
                    year=year,
                    authors=authors,
                    abstract=abstract[:500] + "..." if len(abstract) > 500 else abstract,
                    doi=doi,
                    is_open_access=is_open_access,
                    citation_count=0,  # Requeriría otra API
                    tags=tags
                )
                
                articles.append(article)
                
            except Exception as e:
                print(f"Error parseando artículo: {e}")
                continue
        
        return articles
        
    except Exception as e:
        print(f"Error obteniendo detalles: {e}")
        return []

# ============================================================================
# ENDPOINTS - PUBMED
# ============================================================================

@app.get("/")
async def root():
    """Endpoint raíz"""
    return {
        "message": "MedAlert API v2.0",
        "status": "online",
        "endpoints": {
            "search_pubmed": "/api/pubmed/search",
            "guidelines": "/api/guidelines",
            "health": "/api/health"
        }
    }

@app.get("/api/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "timestamp": datetime.now().isoformat()}

@app.get("/api/pubmed/search", response_model=SearchResponse)
async def search_pubmed(
    query: str = Query(..., description="Término de búsqueda"),
    max_results: int = Query(10, ge=1, le=50, description="Número máximo de resultados"),
    days_back: int = Query(180, ge=1, le=3650, description="Días hacia atrás para buscar"),
    specialty: Optional[str] = Query(None, description="Filtrar por especialidad")
):
    """
    Buscar artículos en PubMed
    
    Ejemplos:
    - /api/pubmed/search?query=sepsis management
    - /api/pubmed/search?query=pediatric pneumonia&max_results=20
    """
    
    try:
        # Agregar especialidad al query si se especifica
        full_query = query
        if specialty and specialty != "Todas":
            full_query = f"{query} AND {specialty}"
        
        # Buscar IDs
        pmids = search_pubmed_ids(full_query, max_results, days_back)
        
        if not pmids:
            return SearchResponse(
                total_results=0,
                results=[],
                query=query,
                filters_applied={"specialty": specialty, "days_back": days_back}
            )
        
        # Obtener detalles
        articles = fetch_pubmed_details(pmids)
        
        return SearchResponse(
            total_results=len(articles),
            results=articles,
            query=query,
            filters_applied={"specialty": specialty, "days_back": days_back}
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error en búsqueda: {str(e)}")

@app.get("/api/pubmed/article/{pmid}", response_model=PubMedArticle)
async def get_article(pmid: str):
    """
    Obtener detalles de un artículo específico por PMID
    """
    try:
        articles = fetch_pubmed_details([pmid])
        
        if not articles:
            raise HTTPException(status_code=404, detail="Artículo no encontrado")
        
        return articles[0]
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error obteniendo artículo: {str(e)}")

# ============================================================================
# ENDPOINTS - GUÍAS CLÍNICAS
# ============================================================================

# Base de datos simulada de guías (en producción esto vendría de DB o scraping)
GUIDELINES_DATABASE = [
    {
        "id": "who-sam-2023",
        "title": "WHO Guidelines for the Management of Severe Acute Malnutrition in Infants and Children",
        "organization": "WHO",
        "year": 2023,
        "specialty": "Pediatría",
        "description": "Guía actualizada para el manejo de desnutrición aguda severa en lactantes y niños, incluyendo protocolos de alimentación terapéutica y monitoreo.",
        "tags": ["Nutrición", "Pediatría", "Emergencias"],
        "link": "https://www.who.int/publications/i/item/9789240082830",
        "is_new": True,
        "last_update": "2023-11"
    },
    {
        "id": "cdc-hai-2024",
        "title": "CDC Guidelines for Preventing Healthcare-Associated Infections",
        "organization": "CDC",
        "year": 2024,
        "specialty": "Medicina Interna",
        "description": "Estrategias basadas en evidencia para prevención de infecciones nosocomiales, incluyendo protocolos de higiene de manos y uso de dispositivos invasivos.",
        "tags": ["Control de Infecciones", "Hospital", "Prevención"],
        "link": "https://www.cdc.gov/infectioncontrol/guidelines/",
        "is_new": False,
        "last_update": "2024-01"
    },
    {
        "id": "nice-sepsis-2024",
        "title": "NICE Clinical Guideline: Sepsis - Recognition, Diagnosis and Early Management",
        "organization": "NICE",
        "year": 2024,
        "specialty": "Medicina Crítica",
        "description": "Guía para reconocimiento temprano y manejo de sepsis en adultos, niños y jóvenes en todos los contextos de atención.",
        "tags": ["Sepsis", "Emergencias", "Cuidados Críticos"],
        "link": "https://www.nice.org.uk/guidance/ng51",
        "is_new": True,
        "last_update": "2024-02"
    },
    {
        "id": "acc-aha-hf-2023",
        "title": "ACC/AHA Guideline for the Management of Heart Failure",
        "organization": "ACC/AHA",
        "year": 2023,
        "specialty": "Cardiología",
        "description": "Recomendaciones actualizadas para diagnóstico y tratamiento de insuficiencia cardíaca, incluyendo terapias farmacológicas y dispositivos.",
        "tags": ["Cardiología", "Insuficiencia Cardíaca", "Tratamiento"],
        "link": "https://www.acc.org/guidelines/about-guidelines-and-clinical-documents",
        "is_new": False,
        "last_update": "2023-10"
    },
    {
        "id": "idsa-cap-2023",
        "title": "IDSA Clinical Practice Guideline for Community-Acquired Pneumonia",
        "organization": "IDSA",
        "year": 2023,
        "specialty": "Infectología",
        "description": "Guía para diagnóstico y manejo empírico de neumonía adquirida en la comunidad en adultos inmunocompetentes.",
        "tags": ["Neumonía", "Antibióticos", "Infecciones"],
        "link": "https://www.idsociety.org/practice-guideline/",
        "is_new": False,
        "last_update": "2023-08"
    },
    {
        "id": "who-maternal-2024",
        "title": "WHO Recommendations for Prevention and Treatment of Maternal Peripartum Infections",
        "organization": "WHO",
        "year": 2024,
        "specialty": "Obstetricia",
        "description": "Guía para prevención y tratamiento de infecciones maternas en el período periparto, incluyendo endometritis y sepsis puerperal.",
        "tags": ["Obstetricia", "Infecciones", "Maternidad"],
        "link": "https://www.who.int/publications/i/item/9789240088450",
        "is_new": True,
        "last_update": "2024-01"
    },
    {
        "id": "aap-htn-2023",
        "title": "AAP Clinical Practice Guideline for Screening and Management of High Blood Pressure in Children",
        "organization": "AAP",
        "year": 2023,
        "specialty": "Pediatría",
        "description": "Recomendaciones para detección, evaluación y manejo de hipertensión arterial en población pediátrica.",
        "tags": ["Hipertensión", "Pediatría", "Prevención"],
        "link": "https://publications.aap.org/pediatrics/",
        "is_new": False,
        "last_update": "2023-09"
    },
    {
        "id": "esc-acs-2024",
        "title": "ESC Guidelines for the Diagnosis and Management of Acute Coronary Syndromes",
        "organization": "ESC",
        "year": 2024,
        "specialty": "Cardiología",
        "description": "Guía europea actualizada para manejo de síndromes coronarios agudos, incluyendo estrategias de reperfusión y antitrombóticos.",
        "tags": ["Cardiología", "SCA", "Emergencias"],
        "link": "https://www.escardio.org/Guidelines",
        "is_new": True,
        "last_update": "2024-02"
    }
]

@app.get("/api/guidelines", response_model=List[Guideline])
async def get_guidelines(
    specialty: Optional[str] = Query(None, description="Filtrar por especialidad"),
    organization: Optional[str] = Query(None, description="Filtrar por organización"),
    search: Optional[str] = Query(None, description="Buscar en título y descripción")
):
    """
    Obtener guías clínicas con filtros opcionales
    
    Ejemplos:
    - /api/guidelines
    - /api/guidelines?specialty=Pediatría
    - /api/guidelines?organization=WHO
    - /api/guidelines?search=sepsis
    """
    
    guidelines = GUIDELINES_DATABASE.copy()
    
    # Aplicar filtros
    if specialty and specialty != "Todas":
        guidelines = [g for g in guidelines if g["specialty"] == specialty]
    
    if organization and organization != "Todas":
        guidelines = [g for g in guidelines if g["organization"] == organization]
    
    if search:
        search_lower = search.lower()
        guidelines = [
            g for g in guidelines 
            if search_lower in g["title"].lower() or search_lower in g["description"].lower()
        ]
    
    return [Guideline(**g) for g in guidelines]

@app.get("/api/guidelines/{guideline_id}", response_model=Guideline)
async def get_guideline(guideline_id: str):
    """
    Obtener detalles de una guía específica
    """
    guideline = next((g for g in GUIDELINES_DATABASE if g["id"] == guideline_id), None)
    
    if not guideline:
        raise HTTPException(status_code=404, detail="Guía no encontrada")
    
    return Guideline(**guideline)

# ============================================================================
# ENDPOINT DE ESTADÍSTICAS
# ============================================================================

@app.get("/api/stats")
async def get_stats():
    """
    Estadísticas generales del sistema
    """
    return {
        "total_guidelines": len(GUIDELINES_DATABASE),
        "organizations": list(set(g["organization"] for g in GUIDELINES_DATABASE)),
        "specialties": list(set(g["specialty"] for g in GUIDELINES_DATABASE)),
        "last_update": max(g["last_update"] for g in GUIDELINES_DATABASE)
    }

# ============================================================================
# MAIN
# ============================================================================

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, reload=True)
