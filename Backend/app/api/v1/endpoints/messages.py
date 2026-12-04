from fastapi import APIRouter, Depends, status

from app.dependencies import get_message_service
from app.schemas.message_schema import MessageCreate, MessageResponse, ManualReplyRequest
from app.services.message_service import MessageService

router = APIRouter(prefix="/tickets/{ticket_id}/messages", tags=["Messages"])


@router.post("", response_model=MessageResponse, status_code=status.HTTP_201_CREATED)
def add_message(
    ticket_id: int,
    payload: MessageCreate,
    service: MessageService = Depends(get_message_service),
) -> MessageResponse:
    return service.add_message(ticket_id, payload)


@router.post("/send-reply", response_model=MessageResponse, status_code=status.HTTP_201_CREATED)
def send_manual_reply(
    ticket_id: int,
    payload: ManualReplyRequest,
    service: MessageService = Depends(get_message_service),
) -> MessageResponse:
    return service.send_reply(ticket_id, payload.body)


@router.get("", response_model=list[MessageResponse])
def get_ticket_messages(
    ticket_id: int,
    service: MessageService = Depends(get_message_service),
) -> list[MessageResponse]:
    return service.list_messages(ticket_id)
