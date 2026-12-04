# Phase 3.1 架构与数据许可

基线：Phase 3.0.3 `2f6a03ba7e3aa6fa1c44c540978b7fa89efa5784`；分支 `phase-3.1`。

## 数据流程

用户问题 → 现有 LLM Adapter 的严格 IntentPlan → `knowledge` 只读意图 → KnowledgeRetrievalService → 当前授权用户的原档案 / Nutrition Engine / 日报 → KnowledgePlan → 后端引用白名单校验 → Shaki 可展开来源卡片。

本版是受约束的抽取式 RAG：DeepSeek 选择和排序已核验的证据；直接回答问题的中文摘要、个人数字和引用由服务端填写。不支持模型自由生成未经校验的营养专业结论。引用不在本次检索结果中时，拒绝模型组织结果，回退到已核验摘要并明确标识。

## 检索与持久化

- Windows 本地 PostgreSQL 16.15 当前没有 vector 扩展；pg_trgm 可用但未安装。本版无需新扩展。
- 使用中文主题同义词映射、已核验关键词与 PostgreSQL 内置 `simple` tsvector GIN 索引。不是向量检索，不能声称具备无限开放词汇语义召回。
- 官方 pgvector 的 Windows 编译需要 Visual Studio C++ 工具与 nmake。未执行安装或管理员系统修改：[官方说明](https://github.com/pgvector/pgvector#windows)。
- 替换边界为 `KnowledgeRetrievalService.retrieve -> RetrievalRead`。未来接入 Embedding Adapter 时，仅处理公开、已许可的知识；本版未实现/调用嵌入模型，也未将个人数据嵌入共享索引。
- 新迁移 `0007_knowledge` 只增加 `knowledge_documents`、`knowledge_chunks` 和检索索引。营养引擎及个人表结构不变。
- 来源具有 document_key、版本、内容 SHA256、复核时间、复核截止时间、状态、许可与定位信息。相同版本导入幂等，内容变更必须新版本；新活动版本将旧版本标为 superseded。
- catalog_only / 未许可 / 已替代 / 过复核期文档不能作为回答证据。同主张冲突或人工标注 conflict 时拒绝综合结论。
- 导入命令：`python scripts/import_knowledge.py`，需要现有本地 DATABASE_URL；只导入仓库内人工核验的 `database/knowledge/approved-v1.json`。没有用户上传知识文档或自动爬书接口。

## 私人上下文与权限

- Agent / knowledge API 继续要求个人 Bearer Token。用户资料与真实日报使用当前请求的既有服务作用域。
- 当前日期类型仍是用户在本机按 user_id + 中国日期明确确认的选择。请求新增可选 day_type + day_date，必须成对提供；旧日期不用于今日比较，不推断训练类型。
- 每次问答重新读取当前档案及目标；用户说“增肌”不会覆盖已保存的维持或减脂目标。
- 数据缺失继续 null / 未知，不按零判断达标。统计仅覆盖已保存记录。
- 公共知识表无 user_id、身体资料、饮食记录或个人向量字段。模型组织问答仅收到问题、必要目标/汇总和公开证据，不收到 Token、数据库凭据或用户数据库 ID。
- 文档永远是数据。导入与检索屏蔽明显指令文本；模型只能返回严格结构化证据 ID，没有工具、SQL、文件路径或导航权限。不是依赖字符串过滤获得权限安全。
- 医疗、孕哺、儿童等超出健康成人范围的问题明确拒答。无来源不造引用。

## DeepSeek 偶发失败

- 原先统一错误无法区分根因；Phase 3.0.3 两次失败的具体原因仍未确定，不能追溯重建未保存的响应。
- 新增空输出、未完成输出、JSON/Schema 错误、网络、超时、限流、HTTP、认证错误类别。诊断只记录类型、HTTP 状态、次数和已有 tool request ID；不记录模型原文、用户输入、凭据或错误输入值。
- JSON 请求提供明确示例和 Schema；保留 temperature=0、关闭 thinking，输出上限从1200调为1600。
- 单次只读语言请求最多2次，每次连接超时4秒、读超时12秒；短退避0.25秒。长 Retry-After、认证或400配置错误不自动重试。没有重放确认、业务工具写入或数据库事务。
- 前端失败消息按当前用户和 API 地址保存本机草稿及原 message_id，显式重试复用请求身份。现有待确认 Action 不被失败消息覆盖。恢复不自动发送或提交。
- DeepSeek 文档提醒 JSON 模式可能空输出：[JSON Output](https://api-docs.deepseek.com/guides/json_mode/)。这只是已知风险，并非此前两次失败的已确认原因。

## API

- `POST /api/v1/agent/messages`：新增 knowledge 意图结果；输入增加可选 day_type/day_date；输出增加 knowledge；已有确认机制不变。
- `GET /api/v1/knowledge/search?q=...`：授权只读检索，返回检索状态、已核验摘要和来源元数据；不接收模型 SQL、个人资料或文件路径。
- 现有 agent/actions 的 get/edit/confirm/cancel、食品、份量、价格、OCR、扫码接口保留。
- FastAPI 为唯一契约。更新 frontend/openapi.json 与 frontend/types/api.ts。

## 来源与许可清单（复核 2026-10-09）

| 来源 | 版本 / 位置 | 使用依据 | 本版导入 |
|---|---|---|---|
| 中国营养学会《中国居民膳食指南》 | 2022 | 官网版权保留；相关图示限定公益传播，未取得本项目正文复用许可 | 仅目录元数据，无正文 / 图表 / 数值表 |
| 中国营养学会《中国居民膳食营养素参考摄入量》 | 2023版 | 官方目录和公开查询不构成明确正文复用授权 | 仅目录元数据，无正文 / 数据表 |
| Jäger 等，ISSN protein and exercise | 2017-06-20；Abstract points 1–2 | CC BY 4.0，保留作者、DOI、来源、许可链接与改写标记 | 1段原创中文摘要，健康运动人群，不作为中国DRIs |
| FDA Interactive Nutrition Facts Label | 页面复核版2026-10-09；protein / carbohydrate / fat / calories / sodium | FDA 网页政策允许原创内容复用，未取第三方图片 | 蛋白质、碳水、脂肪、能量、钠、糖、纤维7段中文概括；不导入美国DV数值 |
| FDA How to Understand and Use the Nutrition Facts Label | 页面复核版2026-10-09；Serving Information / Percent Daily Value | 同上 | 每份、包装、百分比通用阅读说明1段；美国DV不等同中国NRV |
| NIST SP811 | 2008；Appendix B.8 thermochemical calorie | NIST 允许复制未另标版权的公共信息 | 热化学 kcal ↔ kJ 说明1段 |
| Nutrition Agent | v1 | 项目原创已验收规则说明 | 热量策略、蛋白质规则、循环、数据完整性4段；标为 product_rule |

共13份来源目录、11份活动可检索资料、14段摘要。网页未明确发布日期时保存 null，复核日期不冒充发布日期。复核截止用于维护检查，不声称旧研究在期限内就是最新共识。

### 可定位许可与原始来源

- [膳食指南官方目录](https://dg.cnsoc.org/)；[图示使用说明](https://dg.cnsoc.org/imgnewslist_0602_1.htm)。
- [中国DRIs官方目录](https://www.cnsoc.org/drpostand/)。
- [ISSN论文及 Rights and permissions](https://link.springer.com/article/10.1186/s12970-017-0177-8)；[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。
- [FDA网页使用政策](https://www.fda.gov/about-fda/about-website/website-policies)；[标签阅读原文](https://www.fda.gov/food/nutrition-facts-label/how-understand-and-use-nutrition-facts-label)。各基础营养主题的精确链接保存在 approved-v1.json。
- [NIST单位表](https://www.nist.gov/pml/special-publication-811/nist-guide-si-appendix-b-conversion-factors/nist-guide-si-appendix-b8)；[NIST使用声明](https://www.nist.gov/copyrights-disclaimers)。

本版明确不声称已经导入中国指南和DRIs的正文知识。继续扩展这部分前需要取得许可或另找到可合法复用的公开资料。
