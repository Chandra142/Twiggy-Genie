import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.agent.genie_agent import run_genie_turn
from app.database import SessionLocal, get_db
from app.models import Conversation, Message, User
from app.routes.deps import get_current_token, get_current_user
from app.schemas.api import ChatMessageRequest


router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.get("/conversations")
def list_conversations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    convs = (
        db.query(Conversation)
        .filter(Conversation.user_id == user.id)
        .order_by(Conversation.updated_at.desc())
        .limit(30)
        .all()
    )
    return {
        "conversations": [
            {
                "id": c.id,
                "title": c.title,
                "confirmation_stage": c.confirmation_stage,
                "updated_at": c.updated_at.isoformat() + "Z",
            }
            for c in convs
        ]
    }


@router.get("/conversations/{conversation_id}")
def get_conversation(
    conversation_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = db.get(Conversation, conversation_id)
    if conv is None or conv.user_id != user.id:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    messages = (
        db.query(Message)
        .filter(Message.conversation_id == conv.id)
        .order_by(Message.id)
        .all()
    )
    return {
        "id": conv.id,
        "title": conv.title,
        "confirmation_stage": conv.confirmation_stage,
        "messages": [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "tool_calls_trace": m.tool_calls_trace,
                "recommended_dishes": m.recommended_dishes,
                "confirmation_card": m.confirmation_card,
                "order_card": m.order_card,
                "created_at": m.created_at.isoformat() + "Z",
            }
            for m in messages
        ],
    }


@router.delete("/conversations/{conversation_id}")
def delete_conversation(
    conversation_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = db.get(Conversation, conversation_id)
    if conv is None or conv.user_id != user.id:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    db.delete(conv)
    db.commit()
    return {"ok": True}


@router.post("/stream")
async def stream_chat(
    payload: ChatMessageRequest,
    user: User = Depends(get_current_user),
    token: str = Depends(get_current_token),
    db: Session = Depends(get_db),
):
    """Stream a multi-turn Genie conversation step via SSE."""
    if payload.conversation_id:
        conv = db.get(Conversation, payload.conversation_id)
        if conv is None or conv.user_id != user.id:
            raise HTTPException(status_code=404, detail="Conversation not found.")
    else:
        conv = Conversation(user_id=user.id, title="New conversation")
        db.add(conv)
        db.commit()
        db.refresh(conv)

    conv_id = conv.id
    user_id = user.id
    message_text = payload.message.strip()

    async def event_stream():
        # Use a dedicated DB session spanning the async generator lifetime.
        with SessionLocal() as stream_db:
            stream_user = stream_db.get(User, user_id)
            stream_conv = stream_db.get(Conversation, conv_id)
            if stream_user is None or stream_conv is None:
                yield f"event: error\ndata: {json.dumps({'message': 'Session not found.'})}\n\n"
                return
            async for evt in run_genie_turn(
                db=stream_db,
                user=stream_user,
                conv=stream_conv,
                user_message=message_text,
                bearer_token=token,
            ):
                yield f"event: {evt['event']}\ndata: {json.dumps(evt['data'], ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
