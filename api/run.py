"""
api/run.py
Start the FastAPI server via uvicorn.
Usage: python api/run.py
"""
import uvicorn
from dotenv import load_dotenv

load_dotenv()

from config.settings import settings

if __name__ == "__main__":
    uvicorn.run(
        "api.server:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=False,
        log_level=settings.log_level.lower(),
    )
