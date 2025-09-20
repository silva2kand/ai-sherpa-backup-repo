#!/usr/bin/env python3
"""
AI Sherpa Dashboard Master - Complete Implementation
Integrates with multi-agent backend and provides full feature set
"""

import asyncio
import json
import logging
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any

import aiofiles
import aiohttp
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import uvicorn

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Configuration
CONFIG = {
    "dashboard_port": 5000,
    "multi_agent_backend_url": "http://localhost:8005",
    "openrouter_api_key": os.getenv("OPENROUTER_API_KEY", ""),
    "workspace_dir": Path.cwd(),
    "max_file_size": 10 * 1024 * 1024,  # 10MB
    "supported_languages": ["english", "tamil"],
    "agent_types": ["coding", "research", "media", "system", "general"]
}

app = FastAPI(title="AI Sherpa Dashboard Master", version="2.0.0")

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Pydantic models
class ChatMessage(BaseModel):
    message: str
    agent_type: Optional[str] = "general"
    language: Optional[str] = "english"
    context: Optional[Dict[str, Any]] = None

class FileOperation(BaseModel):
    operation: str  # create, read, update, delete
    filename: str
    content: Optional[str] = None
    path: Optional[str] = None

class AgentRequest(BaseModel):
    query: str
    agent_type: str
    language: str = "english"
    context: Optional[Dict[str, Any]] = None

class SystemStatus(BaseModel):
    status: str
    agents: Dict[str, Any]
    performance: Dict[str, Any]
    timestamp: str

# Global state
connected_clients: List[WebSocket] = []
agent_status = {
    "research_agent": {"status": "unknown", "last_check": None},
    "code_agent": {"status": "unknown", "last_check": None},
    "task_coordinator": {"status": "unknown", "last_check": None},
    "agent_manager": {"status": "unknown", "last_check": None}
}

class MultiAgentClient:
    """Client for communicating with multi-agent backend"""
    
    def __init__(self, base_url: str):
        self.base_url = base_url
        self.session = None
    
    async def __aenter__(self):
        self.session = aiohttp.ClientSession()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()
    
    async def process_query(self, query: str, agent_type: str = "general", language: str = "english") -> Dict[str, Any]:
        """Send query to multi-agent backend"""
        try:
            async with self.session.post(
                f"{self.base_url}/process",
                json={"query": query, "agent_type": agent_type, "language": language}
            ) as response:
                if response.status == 200:
                    return await response.json()
                else:
                    return {"error": f"Backend error: {response.status}", "response": "Backend unavailable"}
        except Exception as e:
            logger.error(f"Multi-agent backend error: {e}")
            return {"error": str(e), "response": "Multi-agent backend is not available"}
    
    async def get_health_status(self) -> Dict[str, Any]:
        """Get health status from multi-agent backend"""
        try:
            async with self.session.get(f"{self.base_url}/agent/health") as response:
                if response.status == 200:
                    return await response.json()
                else:
                    return {"status": "unhealthy", "error": f"Status code: {response.status}"}
        except Exception as e:
            return {"status": "unreachable", "error": str(e)}
    
    async def get_agent_types(self) -> List[str]:
        """Get available agent types"""
        try:
            async with self.session.get(f"{self.base_url}/agent-types") as response:
                if response.status == 200:
                    data = await response.json()
                    return data.get("agent_types", CONFIG["agent_types"])
                else:
                    return CONFIG["agent_types"]
        except Exception as e:
            return CONFIG["agent_types"]

# Initialize multi-agent client
multi_agent_client = MultiAgentClient(CONFIG["multi_agent_backend_url"])

@app.on_event("startup")
async def startup_event():
    """Initialize services on startup"""
    logger.info("Starting AI Sherpa Dashboard Master...")
    await check_backend_connectivity()

@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup on shutdown"""
    logger.info("Shutting down AI Sherpa Dashboard Master...")

async def check_backend_connectivity():
    """Check if multi-agent backend is available"""
    try:
        async with multi_agent_client as client:
            status = await client.get_health_status()
            if status.get("status") == "healthy":
                logger.info("✅ Multi-agent backend is available")
            else:
                logger.warning("⚠️ Multi-agent backend is not healthy")
    except Exception as e:
        logger.error(f"❌ Cannot connect to multi-agent backend: {e}")

@app.get("/", response_class=HTMLResponse)
async def dashboard():
    """Serve the main dashboard"""
    try:
        dashboard_path = Path("dashboard_master.html")
        if dashboard_path.exists():
            return FileResponse(dashboard_path)
        else:
            return HTMLResponse(
                "<h1>AI Sherpa Dashboard Master</h1><p>Dashboard HTML file not found</p>",
                status_code=404
            )
    except Exception as e:
        logger.error(f"Error serving dashboard: {e}")
        return HTMLResponse(f"<h1>Error</h1><p>{str(e)}</p>", status_code=500)

@app.post("/api/chat")
async def chat_endpoint(message: ChatMessage):
    """Enhanced chat endpoint with multi-agent support"""
    try:
        async with multi_agent_client as client:
            # Process query through multi-agent backend
            result = await client.process_query(
                query=message.message,
                agent_type=message.agent_type or "general",
                language=message.language or "english"
            )
            
            response_data = {
                "response": result.get("response", "No response from backend"),
                "agent_type": result.get("agent_type", message.agent_type),
                "language": result.get("language", message.language),
                "processing_time": result.get("processing_time", 0),
                "confidence": result.get("confidence", 0.5),
                "sources": result.get("sources", []),
                "timestamp": datetime.now().isoformat()
            }
            
            # Broadcast to connected WebSocket clients
            await broadcast_to_clients({
                "type": "chat_response",
                "data": response_data
            })
            
            return response_data
            
    except Exception as e:
        logger.error(f"Chat endpoint error: {e}")
        error_response = {
            "response": f"Error processing request: {str(e)}",
            "agent_type": message.agent_type or "general",
            "language": message.language or "english",
            "error": True,
            "timestamp": datetime.now().isoformat()
        }
        return error_response

@app.get("/api/agent-types")
async def get_agent_types():
    """Get available agent types from backend"""
    try:
        async with multi_agent_client as client:
            agent_types = await client.get_agent_types()
            return {"agent_types": agent_types}
    except Exception as e:
        logger.error(f"Error getting agent types: {e}")
        return {"agent_types": CONFIG["agent_types"]}

@app.get("/api/system-status")
async def get_system_status():
    """Get comprehensive system status"""
    try:
        async with multi_agent_client as client:
            backend_status = await client.get_health_status()
            
            system_status = {
                "dashboard": {
                    "status": "healthy",
                    "port": CONFIG["dashboard_port"],
                    "connected_clients": len(connected_clients)
                },
                "backend": backend_status,
                "agents": agent_status,
                "configuration": {
                    "supported_languages": CONFIG["supported_languages"],
                    "agent_types": CONFIG["agent_types"],
                    "workspace_dir": str(CONFIG["workspace_dir"])
                },
                "timestamp": datetime.now().isoformat()
            }
            
            return system_status
            
    except Exception as e:
        logger.error(f"Error getting system status: {e}")
        return {
            "dashboard": {"status": "error", "error": str(e)},
            "timestamp": datetime.now().isoformat()
        }

@app.post("/api/files")
async def file_operations(operation: FileOperation):
    """Enhanced file operations"""
    try:
        workspace_path = CONFIG["workspace_dir"]
        file_path = workspace_path / operation.filename
        
        # Security check - ensure file is within workspace
        if not str(file_path.resolve()).startswith(str(workspace_path.resolve())):
            raise HTTPException(status_code=400, detail="Invalid file path")
        
        if operation.operation == "create":
            if file_path.exists():
                raise HTTPException(status_code=400, detail="File already exists")
            
            async with aiofiles.open(file_path, 'w', encoding='utf-8') as f:
                await f.write(operation.content or "")
            
            return {"message": f"File '{operation.filename}' created successfully"}
        
        elif operation.operation == "read":
            if not file_path.exists():
                raise HTTPException(status_code=404, detail="File not found")
            
            async with aiofiles.open(file_path, 'r', encoding='utf-8') as f:
                content = await f.read()
            
            return {"filename": operation.filename, "content": content}
        
        elif operation.operation == "update":
            if not file_path.exists():
                raise HTTPException(status_code=404, detail="File not found")
            
            async with aiofiles.open(file_path, 'w', encoding='utf-8') as f:
                await f.write(operation.content or "")
            
            return {"message": f"File '{operation.filename}' updated successfully"}
        
        elif operation.operation == "delete":
            if not file_path.exists():
                raise HTTPException(status_code=404, detail="File not found")
            
            file_path.unlink()
            return {"message": f"File '{operation.filename}' deleted successfully"}
        
        else:
            raise HTTPException(status_code=400, detail="Invalid operation")
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"File operation error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/files")
async def list_files():
    """List files in workspace"""
    try:
        workspace_path = CONFIG["workspace_dir"]
        files = []
        
        for file_path in workspace_path.rglob("*"):
            if file_path.is_file():
                relative_path = file_path.relative_to(workspace_path)
                files.append({
                    "name": file_path.name,
                    "path": str(relative_path),
                    "size": file_path.stat().st_size,
                    "modified": datetime.fromtimestamp(file_path.stat().st_mtime).isoformat()
                })
        
        return {"files": files}
        
    except Exception as e:
        logger.error(f"Error listing files: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket endpoint for real-time communication"""
    await websocket.accept()
    connected_clients.append(websocket)
    
    try:
        # Send initial status
        await websocket.send_json({
            "type": "connection_established",
            "data": {"message": "Connected to AI Sherpa Dashboard Master"}
        })
        
        while True:
            data = await websocket.receive_json()
            
            if data.get("type") == "ping":
                await websocket.send_json({"type": "pong", "timestamp": datetime.now().isoformat()})
            
            elif data.get("type") == "chat":
                # Process chat through multi-agent backend
                message_data = data.get("data", {})
                async with multi_agent_client as client:
                    result = await client.process_query(
                        query=message_data.get("message", ""),
                        agent_type=message_data.get("agent_type", "general"),
                        language=message_data.get("language", "english")
                    )
                    
                    await websocket.send_json({
                        "type": "chat_response",
                        "data": result
                    })
            
            elif data.get("type") == "status_request":
                status = await get_system_status()
                await websocket.send_json({
                    "type": "status_update",
                    "data": status
                })
                
    except WebSocketDisconnect:
        connected_clients.remove(websocket)
        logger.info("Client disconnected from WebSocket")
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        if websocket in connected_clients:
            connected_clients.remove(websocket)

async def broadcast_to_clients(message: Dict[str, Any]):
    """Broadcast message to all connected WebSocket clients"""
    if connected_clients:
        disconnected = []
        for client in connected_clients:
            try:
                await client.send_json(message)
            except Exception:
                disconnected.append(client)
        
        # Remove disconnected clients
        for client in disconnected:
            connected_clients.remove(client)

@app.get("/api/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "service": "AI Sherpa Dashboard Master",
        "version": "2.0.0",
        "timestamp": datetime.now().isoformat(),
        "features": {
            "multi_agent_integration": True,
            "bilingual_support": True,
            "real_time_communication": True,
            "advanced_file_operations": True,
            "system_monitoring": True
        }
    }

if __name__ == "__main__":
    print("🚀 Starting AI Sherpa Dashboard Master...")
    print(f"📊 Dashboard: http://localhost:{CONFIG['dashboard_port']}")
    print(f"🤖 Multi-Agent Backend: {CONFIG['multi_agent_backend_url']}")
    print(f"📁 Workspace: {CONFIG['workspace_dir']}")
    print("\n🔧 Features Enabled:")
    print("  ✅ Multi-Agent Integration")
    print("  ✅ Bilingual Support (Tamil/English)")
    print("  ✅ Real-time WebSocket Communication")
    print("  ✅ Advanced File Operations")
    print("  ✅ System Health Monitoring")
    print("  ✅ Agent Type Detection & Routing")
    
    uvicorn.run(
        "ai_sherpa_dashboard_master:app",
        host="0.0.0.0",
        port=CONFIG["dashboard_port"],
        reload=True,
        log_level="info"
    )