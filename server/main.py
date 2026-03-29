import uuid
import httpx
import asyncio
from fastapi import FastAPI
from contextlib import asynccontextmanager

from pydantic import BaseModel
from typing import Union, List
import shlex

# 1. 生成 32 位的 UUID (去掉横杠就是 32 位)
SERVER_ID = uuid.uuid4().hex
# 假设我们未来的 Client 运行在本地的 9999 端口
CLIENT_URL = "http://127.0.0.1:9999"
# 当前 Server 自己的运行端口
SERVER_PORT = 8000

# 2. 生命期管理：启动时注册，关闭时清理
@asynccontextmanager
async def lifespan(app: FastAPI):
    print(f"[*] Server starting... Assigned UUID: {SERVER_ID}")
    
    # 模拟向 Client 发起注册请求
    try:
        # 使用 httpx 异步发起 POST 请求，告诉 Client "我上线了"
        async with httpx.AsyncClient() as client:
            await client.post(
                f"{CLIENT_URL}/register", 
                json={"server_id": SERVER_ID, "port": SERVER_PORT}
            )
            print("[*] Successfully registered to Client.")
    except Exception as e:
        # 因为现在 Client 还没写，肯定会连不上，我们先 catch 住别让程序崩溃
        print(f"[!] Warning: Failed to register to Client (Client might not be running yet). Error: {e}")
    
    # 交出控制权，让 FastAPI 开始处理诸如 /heartbeat 和 /execute 的网络请求
    yield 
    
    # 当你在终端按下 Ctrl+C 停止服务时，会执行这里的清理逻辑
    print(f"[*] Server {SERVER_ID} shutting down... ready for destroy.")

# 实例化 FastAPI，并挂载 lifespan
app = FastAPI(lifespan=lifespan)

# 3. 心跳检测接口
@app.get("/heartbeat")
async def heartbeat():
    # 组长要求返回它活着的状态
    return {"status": "healthy"}

# 备注：接下来我们要在这里加 /execute 接口去实际执行 Bash/Git 命令
#--- 1. 定义接收的数据模型 ---
# 组长要求：可以传1个字符串，也可以传个列表
class CommandRequest(BaseModel):
    command: Union[str, List[str]]

# --- 2. 安全规则过滤 (白名单机制) ---
# 允许执行的命令前缀，防止恶意破坏系统 (比如 rm -rf)
ALLOWED_PREFIXES = ("git ", "ls", "pwd", "echo ", "cat ", "cd ")

def is_command_safe(cmd: str) -> bool:
    """简单的安全过滤器"""
    cmd_trimmed = cmd.strip()
    # 只要是以我们允许的命令开头，就放行
    return cmd_trimmed.startswith(ALLOWED_PREFIXES)

# --- 3. 核心执行接口 ---
@app.post("/execute")
async def execute_command(request: CommandRequest):
    # 如果传进来的是单个字符串，包成列表，方便统一用 for 循环处理
    commands = [request.command] if isinstance(request.command, str) else request.command
    
    results = []
    for cmd in commands:
        if not is_command_safe(cmd):
            # 命中过滤规则，直接报错拦截，不往下执行
            results.append({
                "command": cmd,
                "error": "Command blocked by security rules. Only git and basic read commands are allowed."
            })
            continue
            
        # 核心：使用 asyncio 异步创建子进程执行 Bash 命令
        process = await asyncio.create_subprocess_shell(
            cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        
        # 等待命令执行完，并拿回它的标准输出 (stdout) 和报错输出 (stderr)
        stdout, stderr = await process.communicate()
        
        results.append({
            "command": cmd,
            "stdout": stdout.decode("utf-8").strip(),
            "stderr": stderr.decode("utf-8").strip(),
            "return_code": process.returncode
        })
        
    return {"results": results}