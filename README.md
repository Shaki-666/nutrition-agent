# Nutrition Agent

面向中国成年健身用户的饮食管理助手。支持中文自然语言记餐、营养知识问答、食品包装 OCR 和按预算配餐。此仓库是本地 MVP 的作品集版本。

## 核心功能

- **自然语言记餐**使用 DeepSeek Flash 和 Pydantic 解析意图与食品份量。按个人食品库优先匹配，遇到生熟、品牌或份量歧义时请用户补充，确认后通过事务写入 PostgreSQL。
- **营养知识 RAG**使用中文主题词映射和 PostgreSQL 全文索引检索审核过的摘要。DeepSeek 对召回证据排序，后端校验引用并填入实际摄入和营养目标。
- **食品包装 OCR**使用本地 RapidOCR / ONNX Runtime 识别中文配料表和营养成分表。通过方向校正、区域分离及字段过滤生成可编辑草稿，用户核对后保存到个人食品库。
- **营养和配餐**按训练日与休息日计算热量和宏量营养目标，并在预算、剩余热量与饮食偏好约束下生成可编辑的食材和份量组合。

## 本地运行

1. 将 `.env.example` 复制为 `.env`，设置 `POSTGRES_PASSWORD` 并同步更新 `DATABASE_URL`。配置 `NUTRITION_API_TOKEN`、`DEEPSEEK_API_KEY` 和 `DEEPSEEK_MODEL` 以启用对话。
2. 启动 FastAPI 和 PostgreSQL。服务默认在本机监听，可以通过 `http://127.0.0.1:8000/docs` 打开 API 文档。

```powershell
docker compose up -d --build
```

3. 首次启动并完成迁移后，在项目根目录导入公共食品和营养知识。

```powershell
docker compose run --rm --volume "${PWD}/scripts:/app/scripts:ro" backend python scripts/import_public_foods.py
docker compose run --rm --volume "${PWD}/scripts:/app/scripts:ro" backend python scripts/import_knowledge.py
```

4. 启动 uni-app H5 客户端，在设置中使用对应的 API 地址和个人访问令牌。

```powershell
cd frontend
pnpm install
pnpm dev:h5
```

## 验证

原项目在 PostgreSQL 16 环境通过 274 项后端测试，并使用真实 DeepSeek API 和 Android 模拟器验证记餐确认、包装 OCR 与重启恢复流程。

在专用测试数据库中运行后端测试。

```powershell
docker compose exec backend sh -c 'TEST_DATABASE_URL="$DATABASE_URL" pytest -q backend/tests'
```

## 数据与设计

- [公共食品数据来源与许可](docs/phase-3.2.12/SOURCES.md)
- [RAG 检索、引用与资料许可](docs/phase-3.1/ARCHITECTURE.md)
- [营养计算规则](docs/RULES.md)
