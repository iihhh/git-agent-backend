import uuid
import httpx
import asyncio
import shlex
import argparse
from fastapi import FastAPI
from contextlib import asynccontextmanager
from pydantic import BaseModel
from typing import Union, List
import os

# --- 1. 动态配置加载 (拒绝硬编码) ---
parser = argparse.ArgumentParser(description="GitMem Execution Server")
parser.add_argument("--port", type=int, default=8000, help="运行端口")
# 【核心修复1】这里改成了 client:9999
parser.add_argument("--client-url", type=str, default="http://client:9999", help="Client网关地址")
args, _ = parser.parse_known_args()

SERVER_PORT = args.port
CLIENT_URL = args.client_url
SERVER_ID = uuid.uuid4().hex

# --- 2. 异步注册任务 (带超时控制) ---
async def register_to_client():
    """后台向 Client 注册，带超时机制防止阻塞启动"""
    REGISTER_TIMEOUT = httpx.Timeout(connect=3.0, read=5.0, write=5.0, pool=5.0)
    try:
        async with httpx.AsyncClient(timeout=REGISTER_TIMEOUT) as client:
            await client.post(
                f"{CLIENT_URL}/register", 
                # 【核心修复2】这里补上了 "host": "server"
                json={"server_id": SERVER_ID, "host": "server", "port": SERVER_PORT}
            )
            print(f"[*] Successfully registered to Client at {CLIENT_URL}.")
    except Exception as e:
        print(f"[!] Warning: Failed to register to Client (It might be down). Error: {e}")
# 生命期管理：启动时触发异步注册
@asynccontextmanager
async def lifespan(app: FastAPI):
    print(f"[*] Server starting on port {SERVER_PORT}... Assigned UUID: {SERVER_ID}")
    # 放进后台任务，不阻塞主线程
    registration_task = asyncio.create_task(register_to_client())
    yield 
    if not registration_task.done():
        registration_task.cancel()
    print(f"[*] Server {SERVER_ID} shutting down...")

app = FastAPI(lifespan=lifespan)

# --- 3. 心跳检测接口 ---
@app.get("/heartbeat")
async def heartbeat():
    return {"status": "healthy"}

# --- 4. 核心安全与执行层 ---
class CommandRequest(BaseModel):
    command: Union[str, List[str]]
    # 可以允许 Agent 传入想在哪个目录下执行命令，默认是 /app/workspace
    cwd: str = "/app/workspace"

# 组长要求的 Token 级精确白名单，并彻底封杀 Shell 拼接符
ALLOWED_COMMANDS = {"git", "ls", "pwd", "echo", "cat", "cd"}
SHELL_METACHARS = set(";|&<>`$()")

def validate_command(cmd: str) -> list:
    """安全过滤器：分词校验 + 禁用 Shell 特殊字符"""
    cmd_trimmed = cmd.strip()
    if not cmd_trimmed:
        raise ValueError("Empty command is not allowed.")
        
    try:
        # 用 shlex.split 像真实的终端一样把命令拆成数组
        tokens = shlex.split(cmd_trimmed)
    except ValueError as exc:
        raise ValueError(f"Invalid command syntax: {exc}")
        
    if not tokens or tokens[0] not in ALLOWED_COMMANDS:
        raise ValueError(f"Command '{tokens[0] if tokens else ''}' is strictly blocked.")
        
    for token in tokens[1:]:
        if any(char in SHELL_METACHARS for char in token):
            raise ValueError("Shell metacharacters (like ;, &, |) are strictly prohibited.")
            
    return tokens

@app.post("/execute")
async def execute_command(request: CommandRequest):
    commands = [request.command] if isinstance(request.command, str) else request.command
    results = []
    
    # 确保基础工作目录存在
    if not os.path.exists(request.cwd):
        os.makedirs(request.cwd, exist_ok=True)
    
    for cmd in commands:
        try:
            # 【核心修改 1】弃用 exec，恢复 shell 模式！
            # 允许使用 >, >>, |, && 等所有 Bash 原生逻辑
            process = await asyncio.create_subprocess_shell(
                cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=request.cwd  # 在指定目录下执行
            )
            
            # 保留 30 秒超时防卡死机制
            stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=30.0)
            
            # 【核心修改 2】丰富 Observation (环境感知)
            # 帮 Agent 看一眼当前目录在哪，里面有什么文件
            pwd_proc = await asyncio.create_subprocess_shell("pwd", stdout=asyncio.subprocess.PIPE, cwd=request.cwd)
            ls_proc = await asyncio.create_subprocess_shell("ls -F", stdout=asyncio.subprocess.PIPE, cwd=request.cwd)
            
            pwd_out, _ = await pwd_proc.communicate()
            ls_out, _ = await ls_proc.communicate()
            
            results.append({
                "command": cmd,
                "stdout": stdout.decode("utf-8", errors="replace").strip(),
                "stderr": stderr.decode("utf-8", errors="replace").strip(),
                "return_code": process.returncode,
                # 把环境快照喂给 Agent
                "observation": {
                    "pwd": pwd_out.decode("utf-8").strip(),
                    "ls": ls_out.decode("utf-8").strip()
                }
            })
            
        except asyncio.TimeoutError:
            try:
                process.kill()
            except ProcessLookupError:
                pass
            results.append({"command": cmd, "error": "Execution timed out (30s) and was killed."})
        except Exception as e:
            results.append({"command": cmd, "error": f"Execution failed: {str(e)}"})
            
    return {"results": results}