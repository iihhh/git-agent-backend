# GitMem Execution Backend

本模块实现了 GitMem 框架的底层异步 `server-client` 架构，为语言大模型智能体（Agent）提供了一个安全、可控、且支持版本化记忆操作的隔离工作底座。

## ✨ Core Features

* [cite_start]**Asynchronous Client Gateway (中枢代理)**：运行于 `9999` 端口 [cite: 8][cite_start]。负责接收执行节点的动态注册，维护存活状态（Heartbeat 探活），并异步透传 Agent 的 Git 调度指令 [cite: 8, 12]。
* [cite_start]**Lifecycle-Managed Server (隔离沙箱)**：运行于 `8000` 端口 [cite: 8][cite_start]。启动时自动生成 32 位 UUID 向上级网关注册，并提供实时的 `/heartbeat` 健康状态接口 [cite: 8, 12]。
* [cite_start]**Security Sandbox (安全防御机制)**：在服务端实现了严格的命令白名单过滤 [cite: 12][cite_start]。有效拦截 LLM 可能产生的危险指令（如 `rm -rf`），仅放行受信任的 `git` 及基础系统查看命令（如 `pwd`, `ls`） [cite: 5, 8][cite_start]。支持单条或列表形式的批量命令异步调用 [cite: 5]。

## 🚀 Quick Start

[cite_start]环境依赖：`pip install -r requirements.txt` [cite: 5]。

**1. 启动 Client 端 (先启动神经中枢)**
```bash
cd client
uvicorn client:app --reload --port 9999
```

**2. 启动 Server 端 (后启动执行引擎)**
```bash
cd server
uvicorn main:app --reload --port 8000
```
> [cite_start]**Note:** Server 启动后会自动获取自身 UUID，并向 Client 完成注册握手 [cite: 8]。

## 🔌 API Integration (For Agent)

Agent 决策层无需关心底层沙箱，统一通过 Client 进行 API 交互。

[cite_start]**Endpoint:** `POST http://127.0.0.1:9999/agent/execute` [cite: 10]

**Request Example:**
```json
{
  "server_id": "<从 Client 注册日志获取的 UUID>",
  "command": [
    "pwd",
    "git init",
    "git status"
  ]
}
```

**Response Example:**
系统将按序返回执行结果，Agent 可直接解析 `stdout` 或 `stderr` 作为状态反馈。
```json
{
  "results": [
    {
      "command": "git init",
      "stdout": "Initialized empty Git repository...",
      "stderr": "",
      "return_code": 0
    }
  ]
}
```
*(详细的错误拦截提示见代码内部逻辑)*

