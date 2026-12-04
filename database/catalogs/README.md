# 本地公共食品目录

`common_foods_v1.json` 是经选取、核对的来源快照，不是 LLM 输出。

## 初始化数据库

先完成原有 Alembic 迁移，在私密环境配置 `DATABASE_URL` 后，从项目根目录执行：

```powershell
python scripts/import_public_foods.py
```

首次增加 18 个食品参考项；重复执行跳过已有 canonical_name，不覆盖食品、历史饮食或价格。整个导入用一个事务，失败回滚；导入前校验全部食品、单位基准和营养证据。此阶段不修改数据库结构，不新增自动联网查询。

## 从官方数据复现

将目录中的三个来源 URL 下载到 Git 外的目录，分别命名为 `sr.zip`、`survey.zip`、`foundation.zip`：

```powershell
python scripts/extract_usda_foods.py <本机档案目录>
```

脚本验证官方下载快照 SHA256、选中的 FDC ID、六项营养的单位及数值；档案变化时拒绝静默重新导入。公共数据采用 CC0，原始档案可合法下载，但不必把数百 MB 的全集提交到项目。

17 项有真实 FDC 营养数据；馒头仅登记名称，六项未知。圣女果采用明确标记为估算参考的葡萄番茄记录；虾的纤维在来源中缺失，保留 NULL。原来的四条食品不覆盖、不回填。

来源、具体品种、版本、原始英文名称、FDC 编号、每项营养证据保留在 JSON。详细来源和适用限制见 `docs/phase-3.2.12/SOURCES.md`。
