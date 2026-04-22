# 选用轻量级的 Python 基础镜像
FROM python:3.10-slim

# 设置容器内的工作目录
WORKDIR /app

# Client 不需要装 Git，直接装运行必须的几个 Python 库就行
RUN pip install --no-cache-dir fastapi uvicorn httpx pydantic

# 拷贝你的神经中枢代码
COPY client.py .

# 暴露 Client 的 9999 端口
EXPOSE 9999

# 容器启动命令
CMD ["uvicorn", "client:app", "--host", "0.0.0.0", "--port", "9999"]