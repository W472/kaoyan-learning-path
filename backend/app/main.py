"""FastAPI 应用入口：初始化数据库、挂载 API 与前端静态资源。"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .config import APP_NAME, APP_VERSION, FRONTEND_DIR
from .database import SessionLocal, engine
from .models import Base
from .routers import auth, data, graph, mistakes, plans, profile, review, tasks, trials
from .seed_data import initialize_database


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        initialize_database(db)
    yield


app = FastAPI(
    title=APP_NAME,
    version=APP_VERSION,
    description="基于学习画像与知识图谱的考研学习路径规划系统 API",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(profile.router)
app.include_router(graph.router)
app.include_router(plans.router)
app.include_router(tasks.router)
app.include_router(review.router)
app.include_router(trials.router)
app.include_router(mistakes.router)
app.include_router(data.router)


@app.get("/api/health", tags=["system"])
def health():
    return {"ok": True, "app": APP_NAME, "version": APP_VERSION}


# 前端 SPA 由后端直接托管（hash 路由，无需服务端 fallback）
app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
