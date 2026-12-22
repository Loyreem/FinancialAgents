# 第三次实践 · 让准备行情和回测使用同一个文件

假设你把准备好的行情改名了，却只改了写文件的地方。旧文件仍然存在时，回测可能照常跑完，用的却是旧数据。把路径放在一个地方，两个程序就能一起更新。

## 1. 看懂路径

打开 `settings.py`，关注三行代码。

```python
ROOT = Path(__file__).resolve().parent
MARKET_FILE = ROOT / "data" / "btc.csv.gz"
DB_FILE = ROOT / "runtime" / "backtests.sqlite"
```

`__file__` 指向这份 Python 文件，`resolve()` 得到完整路径，`parent` 取它所在的文件夹。把项目换个位置，路径也跟着变。这里的 `ROOT` 是一个 Path 对象，斜杠用来逐层拼接路径。引号里面的空格会保留。

在项目根目录打开 PowerShell，执行下面的命令。它只查看路径和文件是否存在，不会创建数据库。

```powershell
python -B -c "from settings import DB_FILE; print(DB_FILE); print(DB_FILE.is_file())"
```

已有回测历史时，第二行应为 `True`。首次运行前数据库可能还没有创建。想检查文件名末尾是否多了空格，可以用 `print(repr(DB_FILE.name))`。

## 2. 看懂 import

`from settings import MARKET_FILE as FILE` 从配置文件取出行情路径，在当前模块里给它起名叫 `FILE`。同样的路径在 `prepare.py` 中叫 `TARGET`。改完配置后，重启正在运行的服务再验证。

```powershell
python -B -c "import prepare, engine; print(prepare.TARGET); print(engine.FILE); print(prepare.TARGET == engine.FILE)"
```

两条路径应完全相同，最后一行应为 `True`。两次导入都不会自动下载行情或启动回测。

## 3. 用环境变量调整日志

环境变量可以把设置从终端传给程序。打开一个新的 PowerShell 窗口，在项目目录中逐行执行。

```powershell
python -B -c "from settings import log_level; print(log_level())"
$env:FA_LOG_LEVEL = "warning"
python -B -c "from settings import log_level; print(log_level())"
```

如果原先没有设置，第一次输出 `INFO`，第二次输出 `WARNING`。这个窗口里启动的新程序会继承设置。关掉这个窗口即可结束这次实验。

默认级别可以看到正常请求，例如 `POST /preview 200`。设成 `WARNING` 后，普通成功请求不再显示，错误仍然可见。服务启动时打印的网址会一直保留。

## 4. 验证改动

```powershell
python -B -m unittest discover -s tests -p test_settings.py -v
python -B check.py
```

第一条检查路径、导入和日志级别。第二条执行完整离线检查，涵盖回测、历史保存和网页重试。当前后端只用 Python 标准库，前端测试需要 Node.js。引入模型客户端时再为新增的第三方 Python 包登记依赖。
