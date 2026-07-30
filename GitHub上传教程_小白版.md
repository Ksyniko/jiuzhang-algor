# 九章 · ALGOR 上传 GitHub 教程（纯小白版）

> 不用敲命令、不用学 Git 原理。全程用 **GitHub Desktop**（图形界面，点鼠标就行）。
> 预计用时：15 分钟（含下载安装）。

---

## 第 0 步：准备（一次性）

1. 注册 GitHub 账号：打开 https://github.com ，点 **Sign up**，用邮箱注册一个账号，记住**用户名**和**密码**。
2. 下载 GitHub Desktop：打开 https://desktop.github.com ，点 **Download**，安装后打开，用刚才的账号登录。

---

## 第 1 步：把项目"搬进"GitHub Desktop

1. 打开 GitHub Desktop。
2. 顶部菜单 **File → Add Local Repository…**（中文界面叫"添加本地仓库"）。
3. 在弹出的窗口里点 **Choose…**（选择文件夹），找到你的项目文件夹：
   ```
   D:\workbuddy\股票\terminal
   ```
   选中这个 `terminal` 文件夹，点"选择文件夹"。
4. 它会提示 "This directory does not appear to be a Git repository"（不是 Git 仓库）—— 没关系，直接点 **Create repository** 即可。

> 名词解释：这一步只是让 GitHub Desktop"认识"你的文件夹，还没上传。

---

## 第 2 步：检查有没有"误带"机密文件（重要！）

1. 添加后，中间区域会列出**即将提交的所有文件**（Changes 列表）。
2. 在列表里**搜索 / 检查**以下几样，**必须看不到它们**（已被 `.gitignore` 自动排除）：
   - `social_auth.json` —— 你的真实社媒密码，**绝不能出现**。
   - `.workbuddy/` —— 本地内部数据。
   - `brand/`、`__pycache__/`
3. 如果你**确实**看到了 `social_auth.json` 或 `.workbuddy`：
   - 不要继续！先关掉本教程，检查 `.gitignore` 是否正确。或告诉我，我帮你处理。
4. 正常的 Changes 列表应该是一堆 `.py`、`.js`、`.html`、`.css`、`.md`、`LICENSE`、图片等——这些才是要上传的源码。

---

## 第 3 步：写一句提交说明并提交

1. 左下角 **Summary（必填）** 框里填：
   ```
   init: 九章 · ALGOR 开源
   ```
   （这就是这次提交的标题，随便写也行，但别空着。）
2. 下面的 **Description** 可留空。
3. 点 **Commit to main**（提交到 main 分支）。

> 这一步只是"打包"到本地，文件还没到网上。

---

## 第 4 步：一键发布到 GitHub（真正上传）

1. 点顶部 **Publish repository**（发布仓库）—— 第一次会弹窗。
2. 填写：
   - **Name（仓库名）**：填 `jiuzhang-algor`（或你喜欢的英文名，别用中文）。
   - **Description（仓库简介）**：可填下面这句（也可之后在网页改）：
     ```
     九章 · ALGOR —— 多智能体量化投研平台：实时行情、世界指数、市场情绪、量化筛选于一体的本地股票终端。
     ```
   - **Keep this code private**（保持私有）：**不要勾选**（你要开源给别人看，就保持公开 Public）。
3. 点 **Publish repository**。

等进度条走完——**恭喜，你的代码已经上传到 GitHub 了！**

---

## 第 5 步：拿到你的仓库链接（用于宣传）

1. 发布完成后，GitHub Desktop 顶部会有一个 **View on GitHub** 按钮，点它会在浏览器打开你的仓库。
2. 浏览器地址栏的网址就是你的仓库链接，类似：
   ```
   https://github.com/你的用户名/jiuzhang-algor
   ```
3. 把这个链接复制到抖音 / 小红书 / 公众号简介里就行。

---

## 第 6 步（可选）：填英文简介 + 加星标说明

在 GitHub 网页上：

1. 点仓库里的 **README.md** 就能看到你这份中英双语介绍，已经写好了。
2. 点右侧 **About** 旁边的齿轮 ⚙️，可填：
   - **Description（短简介）**：
     ```
     JiuZhang · ALGOR — a local multi-agent quant research terminal: real-time quotes, global indices, market sentiment & quant screening.
     ```
   - **Website（网站）**：可填你的公网部署链接（如果有）。
   - 勾选 **Releases** 和 **Issues** 让他人能提问题。

---

## 以后怎么更新代码？

改完文件后，GitHub Desktop 会自动列出变动：
1. 写一句 Summary（如"修复某某 bug"）。
2. 点 **Commit to main**。
3. 点 **Push origin**（推送到云端）。

就这三下，永远不用重来整个流程。

---

## 常见问题

**Q：上传时要不要勾 "Initialize with README"？**
A：不要。你的文件夹里已经有 README.md 了，勾了反而会冲突。

**Q：我不小心把 social_auth.json 提交了怎么办？**
A：立刻改密码 / 重新生成社媒凭证，并告诉我，我教你怎么从 Git 历史里彻底删掉。

**Q：能用网页直接拖文件夹上传吗？**
A：不推荐。网页拖拽**不会读 `.gitignore`**，极容易把 `social_auth.json`、`.workbuddy` 一起传上去泄露隐私。用本教程的 GitHub Desktop 方法最安全。

**Q：手机能访问我上传的项目吗？**
A：GitHub 是"代码仓库"，不是"运行中的程序"。别人下载你的代码后按 README 启动即可；想让手机直接看效果，用之前部署的公网链接。

---

> 一句话总结：**Add 文件夹 → 检查没机密 → Commit → Publish → 复制链接**。搞定。
