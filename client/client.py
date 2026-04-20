import asyncio
import httpx
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel
from typing import Dict, Union, List

app = FastAPI()

# 内存数据库：用来记住所有向 Client 报到的 Server
# 格式长这样: {"uuid_xxx": {"host": "192.168.1.5", "port": 8000, "status": "alive"}}
servers_db: Dict[str, dict] = {}

# --- 1. 接收 Server 注册的接口 ---
class RegisterRequest(BaseModel):
    server_id: str
    port: int

@app.post("/register")
async def register_server(req: RegisterRequest, request: Request):
    # 【升级 1】动态抓取 Server 的真实 IP！解决未来跨机器部署问题
    client_host = request.client.host if request.client else "127.0.0.1"
    
    servers_db[req.server_id] = {
        "host": client_host,
        "port": req.port,
        "status": "alive"
    }
    print(f"\n[大本营] 🎉 收到新 Server 注册: ID [{req.server_id}] 跑在 [{client_host}:{req.port}]")
    return {"msg": "Registration successful"}

# --- 2. 探活机制 (后台定时任务) ---
async def check_heartbeats():
    async with httpx.AsyncClient() as http_client:
        while True:
            await asyncio.sleep(5)
            for s_id, info in list(servers_db.items()):
                host = info["host"]
                port = info["port"]
                try:
                    # 使用存下来的真实 IP 进行探活
                    resp = await http_client.get(f"http://{host}:{port}/heartbeat", timeout=2.0)
                    if resp.status_code == 200:
                        servers_db[s_id]["status"] = "healthy"
                except Exception:
                    # 防止疯狂刷屏，只有状态改变时才打印警告
                    if servers_db[s_id]["status"] != "dead":
                        print(f"\n[大本营] 🚨 警告: Server {s_id} 心跳丢失！已标记为宕机。")
                        servers_db[s_id]["status"] = "dead"

@app.on_event("startup")
async def startup_event():
    print("[大本营] Client 神经中枢启动完毕，监听 9999 端口...")
    asyncio.create_task(check_heartbeats())

# --- 3. 留给上层 Agent 调用的接口 ---
class ExecuteRequest(BaseModel):
    server_id: str
    command: Union[str, List[str]]
    # 新增这一行！告诉 Client 允许接收 cwd 参数，默认也是 /app/workspace
    cwd: str = "/app/workspace"

@app.post("/agent/execute")
async def agent_execute(req: ExecuteRequest):
    # 【升级 2】规范 HTTP 状态码，拥抱 RESTful 标准
    if req.server_id not in servers_db:
        # 找不到机器 -> 404 Not Found
        raise HTTPException(status_code=404, detail=f"找不到对应的 Server: {req.server_id}")
        
    if servers_db[req.server_id]["status"] == "dead":
        # 机器挂了 -> 503 Service Unavailable
        raise HTTPException(status_code=503, detail="该 Server 已断开连接，无法执行命令")

    host = servers_db[req.server_id]["host"]
    port = servers_db[req.server_id]["port"]
    
    async with httpx.AsyncClient() as http_client:
        try:
            # 【升级 3】超时级联：给网络传输留出 5 秒余量 (Server端是 30 秒)
            resp = await http_client.post(
                f"http://{host}:{port}/execute",
                # 新增 req.cwd！把路径原封不动地透传给底层的 Server
                json={"command": req.command, "cwd": req.cwd},
                timeout=35.0
            )
            
            # 【升级 4】状态码透传：如果 Server 内部爆错了，原样传给 Agent
            if resp.status_code != 200:
                raise HTTPException(status_code=resp.status_code, detail=resp.text)
                
            return resp.json() 
        except httpx.RequestError as e:
            # 网关转发失败 -> 502 Bad Gateway
            raise HTTPException(status_code=502, detail=f"命令转发失败 (Bad Gateway): {str(e)}")