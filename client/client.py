import asyncio
import httpx
from fastapi import FastAPI
from pydantic import BaseModel
from typing import Dict, Union, List

app = FastAPI()

# 这是一个内存数据库，用来记住所有向 Client 报到的 Server
# 格式长这样: {"uuid_xxx": {"port": 8000, "status": "alive"}}
servers_db: Dict[str, dict] = {}

# --- 1. 接收 Server 注册的接口 ---
class RegisterRequest(BaseModel):
    server_id: str
    port: int

@app.post("/register")
async def register_server(req: RegisterRequest):
    servers_db[req.server_id] = {
        "port": req.port,
        "status": "alive"
    }
    print(f"\n[大本营] 🎉 收到新 Server 注册: ID [{req.server_id}] 跑在端口 [{req.port}]")
    return {"msg": "Registration successful"}

# --- 2. 探活机制 (后台定时任务) ---
async def check_heartbeats():
    async with httpx.AsyncClient() as http_client:
        while True:
            await asyncio.sleep(5)  # 每 5 秒巡视一次
            for s_id, info in list(servers_db.items()):
                port = info["port"]
                try:
                    # 去敲 Server 的 heartbeat 门
                    resp = await http_client.get(f"http://127.0.0.1:{port}/heartbeat", timeout=2.0)
                    if resp.status_code == 200:
                        servers_db[s_id]["status"] = "healthy"
                        # print(f"[探活] Server {s_id} 状态正常") # 注释掉防刷屏
                except Exception:
                    print(f"\n[大本营] 🚨 警告: Server {s_id} 心跳丢失！它可能挂了！(准备触发 Reset 机制)")
                    servers_db[s_id]["status"] = "dead"

# 在 Client 启动时，顺便把探活任务也跑起来
@app.on_event("startup")
async def startup_event():
    print("[大本营] Client 神经中枢启动完毕，监听 9999 端口...")
    asyncio.create_task(check_heartbeats())

# --- 3. 留给上层 Agent 调用的接口 ---
class ExecuteRequest(BaseModel):
    server_id: str
    command: Union[str, List[str]]

@app.post("/agent/execute")
async def agent_execute(req: ExecuteRequest):
    """
    Agent 连上大本营后，调用这个接口，大本营负责把命令转发给对应的 Server
    """
    if req.server_id not in servers_db:
        return {"error": f"找不到对应的 Server: {req.server_id}"}
    if servers_db[req.server_id]["status"] == "dead":
        return {"error": "该 Server 已断开连接，无法执行命令"}

    port = servers_db[req.server_id]["port"]
    # 转发给对应的 Server
    async with httpx.AsyncClient() as http_client:
        try:
            resp = await http_client.post(
                f"http://127.0.0.1:{port}/execute",
                json={"command": req.command},
                timeout=30.0
            )
            return resp.json() # 原封不动把结果还给 Agent
        except Exception as e:
            return {"error": f"命令转发失败: {str(e)}"}