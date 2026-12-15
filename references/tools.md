# 本地剪辑工具

在新工作目录里运行，`S` 指向本 Skill 的 scripts 目录。下文按默认安装路径举例。不会从示例链接下载节目。

## 准备

```sh
S="${CODEX_HOME:-$HOME/.codex}/skills/pinhaoju/scripts"
python3 "$S/edit.py" doctor
```

环境需要 Python 3.10+、Node.js、ffprobe、带 libass 和 libx264 的 FFmpeg。可以用 `QIAOMU_FFMPEG`、`QIAOMU_FFPROBE` 指定程序。系统 FFmpeg 缺 libass 时，脚本也会查当前 Python 环境里的 `imageio-ffmpeg`。若需隔离依赖，可在工作目录用 `python3 -m venv .venv`，激活后按需安装 `imageio-ffmpeg numpy scipy soundfile`。ffprobe 仍需单独可用。检索脚本只需 Python 标准库。

若系统 Python 缺少依赖，本机有 uv 和相应缓存时，可离线运行以下命令。将命令末尾的脚本和参数替换成下文所需步骤，所有步骤都使用同一套依赖。

```sh
uv run --offline --no-project --python 3.12 --with imageio-ffmpeg --with numpy --with scipy --with soundfile python "$S/edit.py" doctor
```

## 查台词

```sh
python3 "$S/lines.py" bus=bus.srt world=world.vtt love=love.json --out lines.tsv
python3 "$S/lines.py" --find '喜欢|求婚|认识|不是' --context 1 bus=bus.srt world=world.vtt love=love.json
```

输入用 UTF-8，JSON 支持 Whisper 的 segments 对象或段数组。每个标签对应一个版本。表中依次是标签、原句编号、开始秒、结束秒和文本。检索支持正则，邻接上下文按文件去重。VTT 保留行内标签，时间码未应用 X-TIMESTAMP-MAP。对照视频核实同步。

没有字幕时，先查内置字幕轨或现成的本地识别工具。可用 `ffmpeg -i source.mp4 -vn -ac 1 -ar 16000 speech.wav` 提取语音，再用可用的 Whisper 模型转录。挑句时先多听两边各半秒，找到自然气口再回填入出点。字幕行边界可能落在真实语音中间。

## 编写剪辑单

把 [example.json](../assets/example.json) 复制到工作目录，按实际素材写 `plan.json`。示例基于《暗恋巴士》《小品的世界》《如果爱》的特定版本，全片素材未随包提供。更换片源后重查时间码、尺寸和取景。

- `title` 是片名，`size` 为偶数宽高，默认 `[1920,1080]`，竖版可用 `[1080,1920]`。`fps` 默认为 25，使用整数帧率。选择与原素材接近的帧率。
- `sources` 把自定标签映射到对象。`file` 为本地视频路径，按剪辑单所在目录解析。若音频单独保存，加 `audio` 指向同版同起点的音轨。用 `title`、`page`、`rights` 记录名称、公开出处和授权状态。
- `shots` 按播放顺序排列。`src` 为标签，`start`、`end` 是**原片秒数**，前闭后开。单镜时长等于源长度除以 `speed` 再加 `tail`。镜头边界按累计时间取整到帧，避免连续半拍在 25 fps 下反复舍入造成漂移。
- `speed` 默认为 1，范围 0.5 至 2，原声同步变速保调。先找气口，慎用加速。`tail` 可选，单位为秒，末帧停留并补静音，适合很短的留白。需要活的反应时延长原镜或另找镜头。
- `crop` 是可选的原片像素矩形 `[左,上,宽,高]`。框选后仍会等比铺满、居中裁切。省略时从整幅画面居中取景。竖屏对手戏尽量分镜给说话者。切勿直接套用示例坐标。
- `gain_db` 调整单段原声，默认 0。先比较每个人的说话音量，过轻的段落单独补偿，避免爆音。舞步等只用画面时设 `"mute":true`。没有音轨的视频也需要此字段。
- `text` 可以是一句字符串，也可以是多个 `[起点秒数,字幕]`。起点是**该镜头播放后的相对时间**，已考虑变速。下一条出现时上一条结束，空串可提前清屏。省略则该段无字幕。已有同样的硬字幕时别重复叠加。
- `inserts` 只覆盖画面，保留主镜头的连续声音。每条按 `at` 至 `until` 指定相对本镜头的播放秒数，按顺序放置、互不重叠。`src`、`start` 指向替换画面的片源和原片起点，以正常速度读取。可另填 `crop`。

下例将一个人说完的话跨过两次切画面。先在 sources 里定义 bus 和 agent。

```json
{
  "src": "bus", "start": 115.60, "end": 120.08,
  "text": [[0, "两个人的感情"], [1.28, "一旦产生了经济纠纷"], [3, "就很难分得开了"]],
  "inserts": [
    {"src": "bus", "start": 98.78, "at": 1.28, "until": 3},
    {"src": "agent", "start": 141.06, "at": 3, "until": 4.48}
  ]
}
```

## 找出值得回听的切口

```sh
python3 "$S/pace.py" plan.json
python3 "$S/pace.py" cut-v1
```

剪辑单和工程二选一即可。只需 Python 标准库。检查器从有台词的连续镜头中找出三镜以上近等长、两轮以上固定长短交替的片段，列出最多三处时间范围、镜头编号和时长。显式静音及无台词的镜头会断开统计。对已有工程，它会结合时间线、edit.json 和 ASS 字幕判断。无字幕原声、同一条里的语速和插画面变化需要另行回听。

提示用于定位，不代表片子有问题。比如按一秒、一秒半机械交替了七句，可把听者最急的追问贴近前一句，在荒唐回答前留出看得懂的反应。若重复本身是包袱就保留。零提示也要核对语义、音乐和听感。改剪镜头时要同步调整字幕和音乐。

若从已切好的工程再次取材，成片 SRT 给出的是整片时间。先减去该镜头的成片起点，换算为片段自己的时间码，再写入新计划的 start 和 end。

## 伴奏

不填顶层 `music` 就只保留原声。使用文件时可写 `"music":{"file":"score.wav","start":0,"gain_db":-12,"title":"曲名","rights":"来源及授权情况"}`。也支持 `page`。从 start 起应覆盖全片，脚本不自动循环。默认压低 12 dB，渲染还会随对白压低伴奏。需要落差大的停顿和舞段时先做音量包络，再调整增益。

可选的原创 120 BPM 喜剧律动使用 numpy、scipy 和 soundfile。下面为 30 秒示例，停奏区间按成片秒数填写。它输出主奏混音 score.wav、鼓轨 drums.wav、乐器轨 band.wav。总长至少 6 秒。最好把生成长度留足最终帧取整，停点和尾音按对白重排。

```sh
python3 "$S/groove.py" --seconds 30 --breaks 4.5:5.5,22:23 --end-hit 29 --out score
```

## 构建、预览和交付

```sh
python3 "$S/edit.py" build plan.json cut-v1
python3 "$S/edit.py" render cut-v1 --profile standard
python3 "$S/edit.py" render cut-v1 --profile final
python3 "$S/sync.py" cut-v1 --out sync-v1.json
```

- build 使用新目录，输出预裁切的 MKV、48 kHz 音轨、ASS 和 SRT 字幕、`edit.json`、`assets-manifest.json`、`timeline.json`。改剪辑单后构建新版本。如果只有字幕需要改动，可在 standard 试片后直接改工程的 `captions/chain.ass`，同时更新 SRT，再导出 final。已存在的同名成片受到保护。
- standard 用于审片，保持帧率，长边最多 1280。高于 30 fps 时直接用 final。final 默认全量检查，生成 `renders/final.mp4` 和首帧 `final.jpg`。查看 `reports/contact-sheet.jpg` 和 `reports/render-report.json` 的检查项、警告、响度与 `releaseReady`。不要用已有旧工程的旧成片充当新输出。
- sync 是可选的音频复核，需 numpy 和 scipy。对本工具生成的预剪 MKV 硬切工程，在计划时间前后 250 ms 比较每段原声和成片。可加 `--video 路径` 指定试片。检查 `matched`、`undetermined`、`skipped` 和 `measuredMaxAbsOffsetMs`。退出 0 表示可测段取得可靠匹配，偏移量还要看数值。超过一帧或逐渐偏移就排查帧率、采样率、切点和音轨版本。结果不确定时回听。
- 交付便携工程时，保留时间线、镜头表、来源、预剪素材、字体及其许可、字幕和检查结果。另附本 Skill 的 `scripts/renderer` 连同 MIT 许可。可用 `node renderer/render_project.js cut-v1 --profile final --validation full --json` 在没有旧成片的新副本中导出。排除 `.qiaocut` 缓存。渲染模块来自[向阳乔木 qiaomu-cut](https://github.com/joeseesun/qiaomu-cut-skill)，字体为 [Adobe 思源黑体](https://github.com/adobe-fonts/source-han-sans)，许可见 [LICENSE-font.txt](../assets/LICENSE-font.txt)。
