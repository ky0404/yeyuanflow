# 烨媛筛流 核验服务 —— 只托管报告，不在云端跑检测
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    YSF_PUBLISH_TOKEN=""

WORKDIR /app
COPY yeyuanflow ./yeyuanflow
COPY run_server.py mockrelay.py README.md LICENSE ./
COPY docs ./docs

# 存档目录挂卷，重建容器不丢报告
RUN mkdir -p /app/data
VOLUME ["/app/data"]

EXPOSE 8899

# 未设 YSF_PUBLISH_TOKEN 时自动进入只读模式
CMD ["python", "run_server.py", "--host", "0.0.0.0", "--port", "8899", "--data", "/app/data", "--quiet"]
