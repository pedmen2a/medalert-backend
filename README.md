# MedAlert Backend API
 API REST para MedAlert - Plataforma médica de guías clínicas y literatura científica.
 ## 🚀 Características
 - Búsqueda en tiempo real en PubMed
- Base de datos de guías clínicas (WHO, CDC, NICE, etc.)
- API REST documentada
- CORS configurado para frontend
 ## 🔧 Instalación Local
  pip install -r requirements.txt python3 -m uvicorn main:app –host 127.0.0.1 –port 8000 
 ## 📡 Endpoints
 - `GET /` - Información de la API
- `GET /api/health` - Health check
- `GET /api/pubmed/search?query=<term>` - Buscar en PubMed
- `GET /api/guidelines` - Obtener guías clínicas
 ## 🌐 Despliegue en Render
 1. Conecta este repositorio a Render
2. Render detecta automáticamente `render.yaml`
3. El servicio se despliega automáticamente
 ## 📝 Licencia
 MIT
 Guardar: Ctrl+O, luego Enter, luego Ctrl+X 
