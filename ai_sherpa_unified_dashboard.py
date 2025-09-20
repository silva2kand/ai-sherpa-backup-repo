#!/usr/bin/env python3
"""
AI Sherpa Unified Dashboard - Complete Integration
Consolidates all AI features: LangChain + Docker + HuggingFace + VS Code AI
Preserves all desktop AI functionality while providing unified interface
"""

import asyncio
import json
import logging
import os
import sys
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any

import aiofiles
import aiohttp
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect, BackgroundTasks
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
    "huggingface_server_url": "http://localhost:8000",
    "vscode_ai_backend_url": "http://localhost:8001",
    "advanced_ai_backend_url": "http://localhost:8002",
    "openrouter_api_key": os.getenv("OPENROUTER_API_KEY", ""),
    "workspace_dir": Path.cwd(),
    "max_file_size": 10 * 1024 * 1024,  # 10MB
    "supported_languages": ["english", "tamil"],
    "agent_types": ["coding", "research", "media", "system", "general"],
    "docker_enabled": True,
    "preserve_desktop_ai": True
}

app = FastAPI(title="AI Sherpa Unified Dashboard", version="3.0.0")

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Pydantic models
class UnifiedChatMessage(BaseModel):
    message: str
    agent_type: Optional[str] = "general"
    language: Optional[str] = "english"
    backend: Optional[str] = "auto"  # auto, multi_agent, huggingface, vscode_ai, advanced_ai
    context: Optional[Dict[str, Any]] = None

class DockerServiceControl(BaseModel):
    action: str  # start, stop, restart, status
    service: Optional[str] = "all"  # all, multi_agent, huggingface, vscode_ai

class VSCodeIntegration(BaseModel):
    command: str  # analyze, explain, optimize, refactor, test
    code: Optional[str] = None
    file_path: Optional[str] = None
    language: Optional[str] = "auto"

class SystemStatus(BaseModel):
    status: str
    services: Dict[str, Any]
    docker_status: Dict[str, Any]
    performance: Dict[str, Any]
    timestamp: str

# Global state
connected_clients: List[WebSocket] = []
service_status = {
    "multi_agent_backend": {"status": "unknown", "url": CONFIG["multi_agent_backend_url"], "last_check": None},
    "huggingface_server": {"status": "unknown", "url": CONFIG["huggingface_server_url"], "last_check": None},
    "vscode_ai_backend": {"status": "unknown", "url": CONFIG["vscode_ai_backend_url"], "last_check": None},
    "advanced_ai_backend": {"status": "unknown", "url": CONFIG["advanced_ai_backend_url"], "last_check": None}
}

class UnifiedAIOrchestrator:
    """Unified orchestrator for all AI services"""
    
    def __init__(self):
        self.services = {}
        self.docker_client = None
        self.initialize_services()
    
    def initialize_services(self):
        """Initialize all AI services"""
        logger.info("🚀 Initializing Unified AI Sherpa System...")
        
        # Initialize Docker if enabled
        if CONFIG["docker_enabled"]:
            self.setup_docker()
        
        # Initialize service connections
        asyncio.create_task(self.health_check_loop())
    
    def setup_docker(self):
        """Setup Docker integration"""
        try:
            import docker
            self.docker_client = docker.from_env()
            logger.info("🐳 Docker client initialized")
        except Exception as e:
            logger.warning(f"Docker not available: {e}")
            self.docker_client = None
    
    async def health_check_loop(self):
        """Continuous health check for all services"""
        while True:
            await self.check_all_services()
            await asyncio.sleep(30)  # Check every 30 seconds
    
    async def check_all_services(self):
        """Check health of all services"""
        for service_name, service_info in service_status.items():
            try:
                async with aiohttp.ClientSession() as session:
                    health_url = f"{service_info['url']}/health"
                    if service_name == "multi_agent_backend":
                        health_url = f"{service_info['url']}/agent/health"
                    
                    async with session.get(health_url, timeout=5) as response:
                        if response.status == 200:
                            service_status[service_name]["status"] = "healthy"
                        else:
                            service_status[service_name]["status"] = "unhealthy"
            except Exception:
                service_status[service_name]["status"] = "offline"
            
            service_status[service_name]["last_check"] = datetime.now().isoformat()
    
    async def route_message(self, message: UnifiedChatMessage) -> Dict[str, Any]:
        """Route message to appropriate AI service"""
        backend = message.backend
        
        # Auto-detect best backend if not specified
        if backend == "auto":
            backend = self.select_best_backend(message)
        
        # Route to selected backend
        if backend == "multi_agent":
            return await self.call_multi_agent_backend(message)
        elif backend == "huggingface":
            return await self.call_huggingface_server(message)
        elif backend == "vscode_ai":
            return await self.call_vscode_ai_backend(message)
        elif backend == "advanced_ai":
            return await self.call_advanced_ai_backend(message)
        else:
            # Fallback to multi-agent
            return await self.call_multi_agent_backend(message)
    
    def select_best_backend(self, message: UnifiedChatMessage) -> str:
        """Select best backend based on message content and agent type"""
        if message.agent_type == "coding":
            return "vscode_ai"
        elif message.agent_type == "research":
            return "advanced_ai"
        elif message.language == "tamil":
            return "multi_agent"
        else:
            return "multi_agent"
    
    async def call_multi_agent_backend(self, message: UnifiedChatMessage) -> Dict[str, Any]:
        """Call multi-agent backend"""
        try:
            async with aiohttp.ClientSession() as session:
                payload = {
                    "query": message.message,
                    "agent_type": message.agent_type,
                    "language": message.language
                }
                async with session.post(f"{CONFIG['multi_agent_backend_url']}/agent/process", json=payload) as response:
                    if response.status == 200:
                        result = await response.json()
                        result["backend_used"] = "multi_agent"
                        return result
                    else:
                        raise HTTPException(status_code=response.status, detail="Multi-agent backend error")
        except Exception as e:
            logger.error(f"Multi-agent backend error: {e}")
            return {"error": str(e), "backend_used": "multi_agent"}
    
    async def call_huggingface_server(self, message: UnifiedChatMessage) -> Dict[str, Any]:
        """Call HuggingFace server"""
        try:
            async with aiohttp.ClientSession() as session:
                payload = {
                    "query": message.message,
                    "model": "auto",
                    "language": message.language
                }
                async with session.post(f"{CONFIG['huggingface_server_url']}/generate", json=payload) as response:
                    if response.status == 200:
                        result = await response.json()
                        result["backend_used"] = "huggingface"
                        return result
                    else:
                        raise HTTPException(status_code=response.status, detail="HuggingFace server error")
        except Exception as e:
            logger.error(f"HuggingFace server error: {e}")
            return {"error": str(e), "backend_used": "huggingface"}
    
    async def call_vscode_ai_backend(self, message: UnifiedChatMessage) -> Dict[str, Any]:
        """Call VS Code AI backend"""
        try:
            async with aiohttp.ClientSession() as session:
                payload = {
                    "query": message.message,
                    "type": message.agent_type or "general"
                }
                async with session.post(f"{CONFIG['vscode_ai_backend_url']}/ai/process", json=payload) as response:
                    if response.status == 200:
                        result = await response.json()
                        result["backend_used"] = "vscode_ai"
                        return result
                    else:
                        raise HTTPException(status_code=response.status, detail="VS Code AI backend error")
        except Exception as e:
            logger.error(f"VS Code AI backend error: {e}")
            return {"error": str(e), "backend_used": "vscode_ai"}
    
    async def call_advanced_ai_backend(self, message: UnifiedChatMessage) -> Dict[str, Any]:
        """Call Advanced AI backend"""
        try:
            async with aiohttp.ClientSession() as session:
                payload = {
                    "query": message.message,
                    "agent_type": message.agent_type
                }
                async with session.post(f"{CONFIG['advanced_ai_backend_url']}/ai/query", json=payload) as response:
                    if response.status == 200:
                        result = await response.json()
                        result["backend_used"] = "advanced_ai"
                        return result
                    else:
                        raise HTTPException(status_code=response.status, detail="Advanced AI backend error")
        except Exception as e:
            logger.error(f"Advanced AI backend error: {e}")
            return {"error": str(e), "backend_used": "advanced_ai"}

# Initialize orchestrator
orchestrator = UnifiedAIOrchestrator()

# API Routes
@app.get("/")
async def dashboard():
    """Serve unified dashboard"""
    html_content = """
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>AI Sherpa Unified Dashboard</title>
        <style>
            * { margin: 0; padding: 0; box-sizing: border-box; }
            body { font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); min-height: 100vh; }
            .container { max-width: 1400px; margin: 0 auto; padding: 20px; }
            .header { text-align: center; color: white; margin-bottom: 30px; }
            .header h1 { font-size: 2.5em; margin-bottom: 10px; text-shadow: 2px 2px 4px rgba(0,0,0,0.3); }
            .header p { font-size: 1.2em; opacity: 0.9; }
            .services-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 20px; margin-bottom: 30px; }
            .service-card { background: rgba(255,255,255,0.95); border-radius: 15px; padding: 25px; box-shadow: 0 8px 32px rgba(0,0,0,0.1); transition: transform 0.3s ease; }
            .service-card:hover { transform: translateY(-5px); }
            .service-header { display: flex; align-items: center; margin-bottom: 15px; }
            .service-icon { font-size: 2em; margin-right: 15px; }
            .service-title { font-size: 1.3em; font-weight: bold; color: #333; }
            .status-indicator { width: 12px; height: 12px; border-radius: 50%; margin-left: auto; }
            .status-healthy { background: #4CAF50; }
            .status-unhealthy { background: #FF9800; }
            .status-offline { background: #F44336; }
            .service-description { color: #666; margin-bottom: 15px; line-height: 1.5; }
            .service-actions { display: flex; gap: 10px; flex-wrap: wrap; }
            .btn { padding: 8px 16px; border: none; border-radius: 6px; cursor: pointer; font-size: 0.9em; transition: all 0.3s ease; }
            .btn-primary { background: #667eea; color: white; }
            .btn-secondary { background: #6c757d; color: white; }
            .btn-success { background: #28a745; color: white; }
            .btn-danger { background: #dc3545; color: white; }
            .btn:hover { opacity: 0.8; transform: translateY(-1px); }
            .chat-section { background: rgba(255,255,255,0.95); border-radius: 15px; padding: 25px; margin-bottom: 20px; }
            .chat-input-group { display: flex; gap: 10px; margin-bottom: 15px; }
            .chat-input { flex: 1; padding: 12px; border: 2px solid #ddd; border-radius: 8px; font-size: 1em; }
            .chat-controls { display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 15px; }
            .select-control { padding: 8px 12px; border: 2px solid #ddd; border-radius: 6px; background: white; }
            .chat-output { min-height: 200px; max-height: 400px; overflow-y: auto; border: 2px solid #ddd; border-radius: 8px; padding: 15px; background: #f8f9fa; }
            .docker-section { background: rgba(255,255,255,0.95); border-radius: 15px; padding: 25px; }
            .docker-controls { display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 15px; }
            .docker-status { background: #f8f9fa; border-radius: 8px; padding: 15px; }
            @media (max-width: 768px) {
                .services-grid { grid-template-columns: 1fr; }
                .chat-input-group { flex-direction: column; }
                .chat-controls { justify-content: center; }
                .docker-controls { justify-content: center; }
            }
        </style>
    </head>
    <body>
        <div class="container">
            <div class="header">
                <h1>🤖 AI Sherpa Unified Dashboard</h1>
                <p>LangChain + Docker + HuggingFace + VS Code AI - All in One</p>
            </div>
            
            <div class="services-grid">
                <div class="service-card">
                    <div class="service-header">
                        <span class="service-icon">🧠</span>
                        <span class="service-title">Multi-Agent Backend</span>
                        <span class="status-indicator status-offline" id="multi-agent-status"></span>
                    </div>
                    <div class="service-description">
                        LangChain-powered bilingual agent orchestration with Tamil/English support
                    </div>
                    <div class="service-actions">
                        <button class="btn btn-primary" onclick="testService('multi_agent')">Test</button>
                        <button class="btn btn-secondary" onclick="viewLogs('multi_agent')">Logs</button>
                    </div>
                </div>
                
                <div class="service-card">
                    <div class="service-header">
                        <span class="service-icon">🤗</span>
                        <span class="service-title">HuggingFace Server</span>
                        <span class="status-indicator status-offline" id="huggingface-status"></span>
                    </div>
                    <div class="service-description">
                        HuggingFace model serving with embeddings and RAG capabilities
                    </div>
                    <div class="service-actions">
                        <button class="btn btn-primary" onclick="testService('huggingface')">Test</button>
                        <button class="btn btn-secondary" onclick="openHuggingFace()">Open Web UI</button>
                    </div>
                </div>
                
                <div class="service-card">
                    <div class="service-header">
                        <span class="service-icon">💻</span>
                        <span class="service-title">VS Code AI Backend</span>
                        <span class="status-indicator status-offline" id="vscode-ai-status"></span>
                    </div>
                    <div class="service-description">
                        Advanced code analysis, generation, and VS Code integration
                    </div>
                    <div class="service-actions">
                        <button class="btn btn-primary" onclick="testService('vscode_ai')">Test</button>
                        <button class="btn btn-success" onclick="openVSCode()">Open VS Code</button>
                    </div>
                </div>
                
                <div class="service-card">
                    <div class="service-header">
                        <span class="service-icon">⚡</span>
                        <span class="service-title">Advanced AI Backend</span>
                        <span class="status-indicator status-offline" id="advanced-ai-status"></span>
                    </div>
                    <div class="service-description">
                        Research agents, project mapping, and advanced AI capabilities
                    </div>
                    <div class="service-actions">
                        <button class="btn btn-primary" onclick="testService('advanced_ai')">Test</button>
                        <button class="btn btn-secondary" onclick="viewAdvancedFeatures()">Features</button>
                    </div>
                </div>
            </div>
            
            <div class="chat-section">
                <h2>🗣️ Unified AI Chat</h2>
                <div class="chat-input-group">
                    <input type="text" id="chat-input" class="chat-input" placeholder="Ask anything... (supports Tamil and English)" onkeypress="handleEnter(event)">
                    <button class="btn btn-primary" onclick="sendMessage()">Send</button>
                </div>
                <div class="chat-controls">
                    <select id="agent-type" class="select-control">
                        <option value="general">General</option>
                        <option value="coding">Coding</option>
                        <option value="research">Research</option>
                        <option value="media">Media</option>
                        <option value="system">System</option>
                    </select>
                    <select id="language" class="select-control">
                        <option value="auto">Auto Detect</option>
                        <option value="english">English</option>
                        <option value="tamil">Tamil</option>
                    </select>
                    <select id="backend" class="select-control">
                        <option value="auto">Auto Select</option>
                        <option value="multi_agent">Multi-Agent</option>
                        <option value="huggingface">HuggingFace</option>
                        <option value="vscode_ai">VS Code AI</option>
                        <option value="advanced_ai">Advanced AI</option>
                    </select>
                </div>
                <div id="chat-output" class="chat-output">
                    <p><strong>AI Sherpa:</strong> Hello! I'm your unified AI assistant. I can help with coding, research, system tasks, and more. Try asking me something in English or Tamil!</p>
                </div>
            </div>
            
            <div class="docker-section">
                <h2>🐳 Docker Management</h2>
                <div class="docker-controls">
                    <button class="btn btn-success" onclick="dockerAction('start')">Start All</button>
                    <button class="btn btn-danger" onclick="dockerAction('stop')">Stop All</button>
                    <button class="btn btn-secondary" onclick="dockerAction('restart')">Restart All</button>
                    <button class="btn btn-primary" onclick="dockerAction('status')">Check Status</button>
                </div>
                <div id="docker-status" class="docker-status">
                    <p>Docker status will appear here...</p>
                </div>
            </div>
        </div>
        
        <script>
            // WebSocket connection for real-time updates
            let ws = null;
            
            function connectWebSocket() {
                ws = new WebSocket(`ws://localhost:5000/ws`);
                ws.onmessage = function(event) {
                    const data = JSON.parse(event.data);
                    if (data.type === 'status_update') {
                        updateServiceStatus(data.services);
                    }
                };
                ws.onclose = function() {
                    setTimeout(connectWebSocket, 5000); // Reconnect after 5 seconds
                };
            }
            
            function updateServiceStatus(services) {
                for (const [service, info] of Object.entries(services)) {
                    const statusElement = document.getElementById(`${service.replace('_', '-')}-status`);
                    if (statusElement) {
                        statusElement.className = `status-indicator status-${info.status}`;
                    }
                }
            }
            
            async function sendMessage() {
                const input = document.getElementById('chat-input');
                const output = document.getElementById('chat-output');
                const agentType = document.getElementById('agent-type').value;
                const language = document.getElementById('language').value;
                const backend = document.getElementById('backend').value;
                
                if (!input.value.trim()) return;
                
                const message = input.value;
                input.value = '';
                
                // Add user message to chat
                output.innerHTML += `<p><strong>You:</strong> ${message}</p>`;
                output.scrollTop = output.scrollHeight;
                
                try {
                    const response = await fetch('/api/chat', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({
                            message: message,
                            agent_type: agentType,
                            language: language,
                            backend: backend
                        })
                    });
                    
                    const result = await response.json();
                    
                    if (result.error) {
                        output.innerHTML += `<p><strong>Error:</strong> ${result.error}</p>`;
                    } else {
                        output.innerHTML += `<p><strong>AI (${result.backend_used}):</strong> ${result.response || result.message || 'Response received'}</p>`;
                    }
                } catch (error) {
                    output.innerHTML += `<p><strong>Error:</strong> ${error.message}</p>`;
                }
                
                output.scrollTop = output.scrollHeight;
            }
            
            function handleEnter(event) {
                if (event.key === 'Enter') {
                    sendMessage();
                }
            }
            
            async function testService(service) {
                try {
                    const response = await fetch(`/api/test/${service}`);
                    const result = await response.json();
                    alert(`${service} test: ${result.status}`);
                } catch (error) {
                    alert(`${service} test failed: ${error.message}`);
                }
            }
            
            async function dockerAction(action) {
                const statusDiv = document.getElementById('docker-status');
                statusDiv.innerHTML = '<p>Processing...</p>';
                
                try {
                    const response = await fetch('/api/docker', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ action: action })
                    });
                    
                    const result = await response.json();
                    statusDiv.innerHTML = `<pre>${JSON.stringify(result, null, 2)}</pre>`;
                } catch (error) {
                    statusDiv.innerHTML = `<p>Error: ${error.message}</p>`;
                }
            }
            
            function openHuggingFace() {
                window.open('http://localhost:8000', '_blank');
            }
            
            function openVSCode() {
                // This would typically open VS Code with the AI extension
                alert('VS Code integration - would open VS Code with AI extension');
            }
            
            function viewLogs(service) {
                window.open(`/api/logs/${service}`, '_blank');
            }
            
            function viewAdvancedFeatures() {
                window.open('/api/features', '_blank');
            }
            
            // Initialize
            connectWebSocket();
            
            // Check service status every 30 seconds
            setInterval(async () => {
                try {
                    const response = await fetch('/api/status');
                    const result = await response.json();
                    updateServiceStatus(result.services);
                } catch (error) {
                    console.error('Status check failed:', error);
                }
            }, 30000);
        </script>
    </body>
    </html>
    """
    return HTMLResponse(content=html_content)

@app.post("/api/chat")
async def unified_chat(message: UnifiedChatMessage):
    """Unified chat endpoint"""
    try:
        result = await orchestrator.route_message(message)
        return result
    except Exception as e:
        logger.error(f"Chat error: {e}")
        return {"error": str(e)}

@app.get("/api/status")
async def get_system_status():
    """Get system status"""
    return {
        "status": "operational",
        "services": service_status,
        "docker_enabled": CONFIG["docker_enabled"],
        "timestamp": datetime.now().isoformat()
    }

@app.get("/api/test/{service}")
async def test_service(service: str):
    """Test specific service"""
    if service in service_status:
        await orchestrator.check_all_services()
        return {
            "service": service,
            "status": service_status[service]["status"],
            "last_check": service_status[service]["last_check"]
        }
    else:
        raise HTTPException(status_code=404, detail="Service not found")

@app.post("/api/docker")
async def docker_control(control: DockerServiceControl):
    """Control Docker services"""
    if not orchestrator.docker_client:
        return {"error": "Docker not available"}
    
    try:
        if control.action == "start":
            # Start docker-compose services
            result = subprocess.run(["docker-compose", "up", "-d"], 
                                  capture_output=True, text=True, cwd="ai-sherpa/backend")
            return {"action": "start", "output": result.stdout, "error": result.stderr}
        
        elif control.action == "stop":
            result = subprocess.run(["docker-compose", "down"], 
                                  capture_output=True, text=True, cwd="ai-sherpa/backend")
            return {"action": "stop", "output": result.stdout, "error": result.stderr}
        
        elif control.action == "restart":
            result = subprocess.run(["docker-compose", "restart"], 
                                  capture_output=True, text=True, cwd="ai-sherpa/backend")
            return {"action": "restart", "output": result.stdout, "error": result.stderr}
        
        elif control.action == "status":
            result = subprocess.run(["docker-compose", "ps"], 
                                  capture_output=True, text=True, cwd="ai-sherpa/backend")
            return {"action": "status", "output": result.stdout, "error": result.stderr}
        
        else:
            return {"error": "Invalid action"}
    
    except Exception as e:
        return {"error": str(e)}

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket for real-time updates"""
    await websocket.accept()
    connected_clients.append(websocket)
    
    try:
        while True:
            # Send periodic status updates
            await asyncio.sleep(30)
            await websocket.send_json({
                "type": "status_update",
                "services": service_status,
                "timestamp": datetime.now().isoformat()
            })
    except WebSocketDisconnect:
        connected_clients.remove(websocket)

if __name__ == "__main__":
    print("🚀 Starting AI Sherpa Unified Dashboard...")
    print(f"🌐 Dashboard: http://localhost:{CONFIG['dashboard_port']}")
    print("🔗 Features: LangChain + Docker + HuggingFace + VS Code AI")
    print("🛡️ Preserving all desktop AI functionality")
    
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=CONFIG["dashboard_port"],
        log_level="info"
    )