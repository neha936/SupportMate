from fastapi import APIRouter

from app.api.v1.endpoints import ai, customers, dashboard, gmail, knowledge, messages, tickets

api_router = APIRouter()
api_router.include_router(tickets.router)
api_router.include_router(customers.router)
api_router.include_router(messages.router)
api_router.include_router(dashboard.router)
api_router.include_router(gmail.router)
api_router.include_router(knowledge.router)
api_router.include_router(ai.router)
