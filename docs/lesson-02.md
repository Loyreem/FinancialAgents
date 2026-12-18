# 第二次实践 · 一次回测怎样保存到数据库

## 从页面追到一行数据

打开「历史记录」，勾选两组 RSI 实验。选中的两份结果应只在信号确认方式上有差异。记录编号、成交笔数和净盈亏。刷新页面后，再次打开历史列表，核对数量。

浏览器发出 POST /run 请求后，app.py 先调用 engine.run 完成计算，再调用 history.py 的 save。一次成功运行在 runs 表中新增一行。即使参数一样，也会获得新编号。id 是主键，也就是这一行的唯一编号。config 保存策略参数，trade_count 和 pnl 是成交笔数与净盈亏。snapshot 保存压缩后的完整结果，包括每笔成交、主周期 K 线和权益曲线。

## 亲手核对

在项目目录的 PowerShell 中运行 `python`，看到 `>>>` 后逐行输入以下 Python 代码。连接参数 mode=ro 代表只读。

```python
import sqlite3
db = sqlite3.connect("file:runtime/backtests.sqlite?mode=ro", uri=True)
sql = "SELECT id, strategy, trade_count, ROUND(pnl, 2) FROM runs ORDER BY id"
print(db.execute(sql).fetchall())
db.close()
exit()
```

SELECT 选列，FROM 指定表，ROUND 把金额四舍五入到两位小数，ORDER BY id 按编号从小到大排序。网页按相反顺序显示，核对时按编号匹配。要把最新一条排在前面，可以试着将末尾改为 ORDER BY id DESC。

## 代码和数据各自保存在哪里

回到 PowerShell，运行 `git status --short` 和 `git check-ignore -v runtime/backtests.sqlite`。M 代表已修改，?? 代表新建且未跟踪。检查 Git 忽略数据库的具体原因。分支上的新代码在提交之前仍然是工作区改动。

下一次动手任务可以在上一条查询中增加一列，读取每次回测的手续费。提示：字段名是 fees。
