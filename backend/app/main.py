from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from typing import Dict
import uuid
import json
import logging

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

from app.database import init_db, get_db
from app.models import Case, Conversation, Message
from app.schemas import CaseCreate, CaseResponse, HelpRequest, AnalysisResponse
from app.agents.opposing_counsel import OpposingCounselAgent
from app.agents.observer import ObserverAgent
from app.agents.analyzer import AnalyzerAgent

# Initialize FastAPI app
app = FastAPI(title="Law Simulation API")

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],  # Vite default port
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize database on startup
@app.on_event("startup")
def startup_event():
    init_db()

# Initialize AI agents
opposing_agent = OpposingCounselAgent()
observer_agent = ObserverAgent()
analyzer_agent = AnalyzerAgent()

# In-memory storage for active sessions (in production, use Redis)
active_sessions: Dict[str, Dict] = {}


def _restore_session_from_db(session_id: str, db: Session) -> Dict | None:
    try:
        conversation = db.query(Conversation).filter(Conversation.session_id == session_id).first()
        if not conversation:
            return None
        case = db.query(Case).filter(Case.id == conversation.case_id).first()
        msgs = (
            db.query(Message)
            .filter(Message.conversation_id == conversation.id)
            .order_by(Message.timestamp.asc())
            .all()
        )
        return {
            "case_id": case.id,
            "conversation_id": conversation.id,
            "case_details": {
                "case_type": case.case_type,
                "facts": case.facts,
                "charges": case.charges,
                "evidence": case.evidence,
            },
            "messages": [{"role": m.role, "content": m.content} for m in msgs],
        }
    except Exception as e:
        logger.error(f"Failed to restore session {session_id} from DB: {e}")
        return None


@app.post("/api/case/create", response_model=CaseResponse)
async def create_case(case_data: CaseCreate, db: Session = Depends(get_db)):
    """Create a new case and simulation session"""
    try:
        # Validate input data
        if not case_data.facts or not case_data.charges:
            raise HTTPException(status_code=400, detail="Case facts and charges are required")
            
        # Create case in database
        new_case = Case(
            case_type=case_data.case_type,
            facts=case_data.facts,
            charges=case_data.charges,
            evidence=case_data.evidence
        )
        db.add(new_case)
        db.commit()
        db.refresh(new_case)
        
        # Create conversation session
        session_id = str(uuid.uuid4())
        new_conversation = Conversation(
            case_id=new_case.id,
            session_id=session_id
        )
        db.add(new_conversation)
        db.commit()
        db.refresh(new_conversation)
    except HTTPException as e:
        db.rollback()
        raise e
    except Exception as e:
        db.rollback()
        logger.error(f"Error creating case: {str(e)}")
        raise HTTPException(status_code=500, detail="Error creating case")
    
    # Store in active sessions
    active_sessions[session_id] = {
        "case_id": new_case.id,
        "conversation_id": new_conversation.id,
        "case_details": {
            "case_type": case_data.case_type,
            "facts": case_data.facts,
            "charges": case_data.charges,
            "evidence": case_data.evidence
        },
        "messages": []
    }
    
    return CaseResponse(
        id=new_case.id,
        case_type=new_case.case_type,
        facts=new_case.facts,
        charges=new_case.charges,
        evidence=new_case.evidence,
        session_id=session_id
    )


@app.websocket("/ws/simulation/{session_id}")
async def simulation_websocket(websocket: WebSocket, session_id: str, db: Session = Depends(get_db)):
    """WebSocket for real-time courtroom simulation"""
    # Ensure session exists; try to restore from DB if missing (handles server reloads)
    if session_id not in active_sessions:
        restored = _restore_session_from_db(session_id, db)
        if restored:
            active_sessions[session_id] = restored
        else:
            # Accept then close with error so the client gets a clean signal
            await websocket.accept()
            await websocket.send_json({"error": "Session not found"})
            await websocket.close(code=4404)
            return

    try:
        await websocket.accept()
    except Exception as e:
        logger.error(f"WebSocket accept failed: {e}")
        try:
            await websocket.close(code=1011)
        finally:
            return

    session_data = active_sessions[session_id]
    
    # Validate session
    if session_id not in active_sessions:
        await websocket.send_json({"error": "Invalid session ID"})
        await websocket.close()
        return
    
    session_data = active_sessions[session_id]
    
    try:
        # Send initial greeting from opposing counsel
        initial_message = "Your Honor, I'm ready to proceed. I will be representing the prosecution/opposition in this matter."
        
        # Save to database
        db_message = Message(
            conversation_id=session_data["conversation_id"],
            role="opponent",
            content=initial_message
        )
        db.add(db_message)
        db.commit()
        
        session_data["messages"].append({
            "role": "opponent",
            "content": initial_message
        })
        
        await websocket.send_json({
            "type": "message",
            "role": "opponent",
            "content": initial_message
        })
        
        # Listen for lawyer messages
        while True:
            data = await websocket.receive_text()
            message_data = json.loads(data)
            
            if message_data.get("type") == "lawyer_message":
                lawyer_message = message_data.get("content")
                
                # Save lawyer message
                db_message = Message(
                    conversation_id=session_data["conversation_id"],
                    role="lawyer",
                    content=lawyer_message
                )
                db.add(db_message)
                db.commit()
                
                session_data["messages"].append({
                    "role": "lawyer",
                    "content": lawyer_message
                })
                
                # Get opponent response
                logger.info(f"Getting response from opposing counsel for session {session_id}")
                opponent_response = await opposing_agent.respond(
                    case_details=session_data["case_details"],
                    conversation_history=session_data["messages"],
                    lawyer_message=lawyer_message
                )
                logger.info(f"Opponent response received: {opponent_response[:50]}...")
                
                # Save opponent message
                db_message = Message(
                    conversation_id=session_data["conversation_id"],
                    role="opponent",
                    content=opponent_response
                )
                db.add(db_message)
                db.commit()
                
                session_data["messages"].append({
                    "role": "opponent",
                    "content": opponent_response
                })
                
                # Send to client
                await websocket.send_json({
                    "type": "message",
                    "role": "opponent",
                    "content": opponent_response
                })
    
    except WebSocketDisconnect:
        logger.info(f"WebSocket disconnected for session {session_id}")
    except Exception as e:
        logger.error(f"Error in WebSocket for session {session_id}: {str(e)}", exc_info=True)
        try:
            await websocket.send_json({"error": str(e)})
        except:
            pass


@app.post("/api/help")
async def get_help(help_request: HelpRequest):
    """Get assistance from the observer/mentor AI"""
    
    if help_request.session_id not in active_sessions:
        logger.warning(f"Help requested for invalid session: {help_request.session_id}")
        raise HTTPException(status_code=404, detail="Session not found")
    
    session_data = active_sessions[help_request.session_id]
    
    try:
        logger.info(f"Help requested - Type: {help_request.help_type}, Session: {help_request.session_id}")
        help_response = await observer_agent.provide_help(
            case_details=session_data["case_details"],
            conversation_history=session_data["messages"],
            help_type=help_request.help_type,
            custom_query=help_request.custom_query
        )
        
        logger.info(f"Help response generated successfully")
        return {"content": help_response}
    
    except Exception as e:
        logger.error(f"Error in help endpoint: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/analyze/{session_id}", response_model=AnalysisResponse)
async def analyze_case(session_id: str, db: Session = Depends(get_db)):
    """Analyze the case and provide win probability and cons"""
    
    if session_id not in active_sessions:
        raise HTTPException(status_code=404, detail="Session not found")
    
    session_data = active_sessions[session_id]
    
    try:
        win_prob, cons = await analyzer_agent.analyze_case(
            case_details=session_data["case_details"],
            conversation_history=session_data["messages"]
        )
        
        # Update database
        conversation = db.query(Conversation).filter(
            Conversation.session_id == session_id
        ).first()
        
        if conversation:
            conversation.win_probability = win_prob
            conversation.case_cons = "\n".join(cons)
            db.commit()
        
        return AnalysisResponse(
            win_probability=win_prob,
            case_cons=cons
        )
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/")
async def root():
    return {"message": "Law Simulation API is running"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
