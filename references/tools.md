# 本地剪辑工具

在新工作目录里运行，`S` 指向本 Skill 的 scripts 目录。下文按默认安装路径举例。所有剪辑单读取本地素材，示例中的出处链接仅作记录。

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

## 逐帧扫描参考片

本地参考视频要带完整时间戳。基础扫描用 FFmpeg、ffprobe 和 NumPy，查重复声音另需 SciPy。输出目录用新的或空的目录。只读原片。每个 `--strip` 会重新解码到指定帧，先扫全片再挑少量切口。

```sh
python3 "$S/frame_scan.py" reference.mp4 --out scan
# 以下数字仅示意，按这条片真实的帧数、时间范围和候选表调整
python3 "$S/frame_scan.py" reference.mp4 --out check --review review.json \
  --strip 249 --strip 620 --phrase 72:73 --phrase 88:89
```

- `frames.csv` 每个显示帧一行。起点为第一帧，结束时间不含本帧之后的画面。`rgb_delta` 是缩小后的相邻帧 RGB 平均绝对差，`change_frac` 是变化较大的像素占比。`audio_dbfs` 为这一帧时间内的单声道均方根电平，空值表示没有对应音频样本。不能用音量判断说话人。
- `score` 扣除邻域的典型运动量，再降低小面积变化的权重。`auto` 是达到阈值的候选，`cut` 是应用修订后选取的边界。`shots.csv` 按边界生成连续半开区间。`summary.json` 汇总覆盖和修订。灯光闪烁多时可提高 `--threshold`，漏掉暗景时降低默认值 12。改变阈值后重新核对修订。未传修订表时，分镜表里的每个切点都只是候选。遇到舞台变色，逐帧看背景轮廓和关节位置是否连续，连续则移除这个切点。
- 同一版片源第一次不传 `--review`。复看后准备 `review.json`，例如 `{"add":[439,839],"remove":[1282]}`。只删除本次确实命中的候选。传入 `--strip F` 会得到从 F−3 到 F+3 的连续帧图，片头片尾按实际范围截取。文件名写明首尾帧。逐帧图保留原显示宽高比，非方像素片源也应核对腿部比例。
- `--phrase 开始秒:结束秒` 从整条混音里找与指定声音相似且不重叠的位置，结果在 `phrases.csv`。只比较同版本的波形。先挑一段少对白的 1–3 秒乐句，再用另两个位置核对间隔。结果是最佳候选，低相关、纯节拍或几个窗口不一致时要回听，不能据此认定重复、拍速或版权归属。

## 查台词

```sh
python3 "$S/lines.py" past=past.srt now=now.vtt --out lines.tsv
python3 "$S/lines.py" --find '拍|相册|看这儿' --context 1 past=past.srt now=now.vtt
```

输入用 UTF-8，JSON 支持 Whisper 的 segments 对象或段数组。每个标签对应一个版本。表中依次是标签、原句编号、开始秒、结束秒和文本。检索支持正则，邻接上下文按文件去重。VTT 保留行内标签，时间码未应用 X-TIMESTAMP-MAP。对照视频核实同步。

没有字幕时，先查内置字幕轨或现成的本地识别工具。可用 `ffmpeg -i source.mp4 -vn -ac 1 -ar 16000 speech.wav` 提取语音，再用可用的 Whisper 模型转录。挑句时先多听两边各半秒，找到自然气口再回填入出点。字幕行边界可能落在真实语音中间。

## 编写剪辑单

选择一份剪辑单复制到工作目录，命名为 `plan.json`。两份示例都只提供剪辑安排，实际视频需要另备。按手头素材调整文件名、时间码、字幕和取景。

- [dialogue.json](../assets/dialogue.json) 演示两段自录视频轮流接话。按原示例拍摄时，`past.mp4` 至少 6.4 秒，`now.mp4` 至少 6.8 秒，两个文件都带原声。片尾字幕消失后仍保留真实画面。
- [example.json](../assets/example.json) 演示三部作品之间的接话、变速和裁切。时间码对应《暗恋巴士》《小品的世界》《如果爱》的特定版本。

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

## 按参考安排舞段

剪[对白与副歌](encore.md)里的双副歌时，先看目标帧数和配乐参数。有剪辑单或工程后，再核对一次。

```sh
M="$S/../assets/encore.json"
python3 "$S/pace.py" --map "$M"
python3 "$S/pace.py" plan.json --map "$M"
python3 "$S/pace.py" cut-v1 --map "$M"
python3 "$S/pace.py" --map "$M" --bpm 120 --fps 30
```

- 换参考时复制节奏表到工作目录。按成片绝对秒填写每段 `cuts`，最后一项是出点。可选的 `break` 为伴奏收掉和恢复的秒数，可以跨过画面出点。对白和动作另排，节奏表不会修改工程。
- 只有新歌从同一拍起、乐句拍数也相同时才用 `--bpm`。换算时所有时间乘以原 BPM 除以新 BPM，再将各个边界取整到帧。新歌有前奏、变速或不同乐句时，按实听重填。核对已有工程时自动取工程帧率，省略 `--fps`。
- 对无留帧的静音动作，可用 `speed = (end - start) × fps / 目标帧数` 估算速度。动作不自然就换入出点或换镜头。数拍和对白按原声气口剪。
- 检查器把每个目标起点和显式关闭原声的镜头逐一匹配，允许前后相差一帧，另查末镜结束。剪辑单用 `mute: true`，工程用 `sourceAudio: false`。例如 25 fps 下应在 01:21.92 切，实际在 01:22.08，就晚了四帧。若下个切点已对齐，只调整共用这个切口的两镜。这里不分析音轨，仍要回听停奏和查看动作。

## 选曲和试剪

按[选曲与全程律动](music.md)实际查榜、听歌、记录打分理由。下面只示意数据格式，名称、证据和时间均需替换。脚本只读本地文件，不会查榜、核验来源或自动识别动作。

`songs.json` 是数组，每首歌填一个对象。`track` 写全艺人、曲名和具体版本。五项为 0–10 分。缺热度证据写 `"heat":null` 并省略 `evidence`，进入待核验列表，不参与百分制排名。脚本只检查证据字段是否有值，日期、榜种、版本和统计口径由剪辑者核实。

```json
[
  {
    "track": "艺人 / 曲名 / 版本",
    "scores": {"story": 9, "motion": 8, "heat": 7, "variation": 8, "voice": 9},
    "evidence": {"source": "来源链接", "date": "榜期", "checked": "采集时间含时区", "metric": "榜单名称及排名或使用量"}
  }
]
```

`trial.json` 填无配乐、带原声的短版 MP4，音画从零开始、等长，建议 8–20 秒，最长 60 秒。路径相对于 JSON。所有时间单位为秒。`actions` 为画面内两次真正发力的时刻，`speech` 为对白区间，`hits` 为每个源音乐文件中对应的两次重音。第一重音前后要有足够音乐覆盖整段。动作与重音都要实际听看并标记。

```json
{
  "dry": "dry.mp4", "actions": [3, 5], "speech": [[0, 2.9], [7.2, 9.8]],
  "songs": [
    {"track": "甲", "file": "a.wav", "hits": [11, 13]},
    {"track": "乙", "file": "b.wav", "hits": [8, 10.08]},
    {"track": "丙", "file": "c.wav", "hits": [15, 16.95]}
  ]
}
```

```sh
python3 "$S/music.py" rank songs.json > ranking.json
python3 "$S/music.py" trial trial.json auditions --reel
```

`rank` 只需 Python 标准库。`trial` 另需工具检查通过的 FFmpeg、ffprobe、NumPy 和 SoundFile。每批 1–3 条，在新目录生成独立视频和 `comparison.json`。每版复制同一视频流，按标注的第一处重音对齐，音乐片段统一到 −22 dBFS RMS 起点，遇对白压低 5 dB，三版共用同一防削波增益。RMS 相近仍需回听感知响度。试剪导出的是混音，不要再当成配乐轨叠到对白上。

- `--reel` 另存带字母和曲名的 `comparison.mp4`，按输入顺序连播，使用同一段画面和各版混音，拼好音频再统一编码。省略此选项可只看独立版，适合先盲听。新片选曲可对照[三曲实剪与定剪](music.md#三曲实剪与定剪)。
- `actions_s` 和 `hits_s` 分别保留两个动作和源音乐重音的秒数。`second_hit_minus_action_ms` 为第二处音乐重音减去动作时间，正数表示音乐晚，负数表示音乐早。读数来自手工标记，仍要看中间动作和下一镜。独立版和连播版都要回听起始、换曲和末尾，排除编码造成的偏移。
- 有些扩展名为 MP3 的片段实际是 AAC，快速跳转会偏离目标。脚本从头解码，重采样到 48 kHz 后按采样点截取。遇到长度不足，先检查音源版本、文件起点与前后余量，换完整片段或换乐句。不要补静音冒充完整试剪。

## 从原曲取循环底乐

没有同版伴奏时，选一段恒速、节拍和编曲稳定、每轮唱词不同的原曲，核准第一拍、BPM、每轮拍数和连续完整轮数。下面是实剪所用速度的示例，另需 SciPy。

```sh
python3 "$S/music.py" loop song.mp3 bed.wav --start 3.77 --bpm 128 --beats 8 --repeats 20
```

从 3.77 秒起对齐 20 轮，逐声道取时频中位数，输出一轮 8 拍的 48 kHz 立体声 WAV。支持 3–32 轮，总采样段最多 120 秒。只估计反复出现的声部，重复唱词也可能留下。连放几轮检查接缝、空心感和重拍漂移，失败时换片段、改用器乐版或分轨。将合格底乐按乐句铺满需要的时段，在剧情触发处交叉淡入同拍的完整原曲，再按对白调整强弱，导出整条配乐后交给渲染器。

## 伴奏

不填顶层 `music` 就只保留原声。使用文件时可写 `"music":{"file":"score.wav","start":0,"gain_db":-12,"title":"曲名","rights":"来源及授权情况"}`。也支持 `page`。从 start 起应覆盖全片，脚本不自动循环。默认压低 12 dB，渲染还会随对白压低伴奏。需要落差大的停顿和舞段时先做音量包络，再调整增益。

可选的合成器乐伴奏使用 numpy、scipy 和 soundfile，默认 120 BPM，四四拍。输出配乐混音 score.wav、鼓轨 drums.wav、乐器轨 band.wav。总长至少 6 秒，按取整后的成片时长留足。下面两条命令分别生成短版和 115 BPM 双副歌版。

```sh
python3 "$S/groove.py" --seconds 30 --breaks 4.5:5.5,22:23 --end-hit 29 --out score
python3 "$S/groove.py" --seconds 165.44 --bpm 115 --chorus 64.696:90.73,139.826:165.44 --breaks 90.73:91.65 --verse-db -11 --out dance
```

`--chorus` 让副歌从最近的小节首拍起，铜管在同一乐句重复 1.5 拍和 2.5 拍的对答。`--breaks` 精确指定停奏区间。参数都用成片秒数。示例生成新伴奏，未包含参考原曲或实剪用的乐器音源。

第二条命令的 `--verse-db -11` 会把副歌以外的配乐降低 11 dB，进舞前用 0.22 秒抬起，出舞后用 0.12 秒收回。第一段在 90.73 秒停奏，91.16 秒先进人声，91.65 秒再让伴奏回来。剪辑单里用 `"music":{"file":"dance/score.wav","gain_db":-3}` 试听，初始音量相当于对白下 −14 dB、舞段 −3 dB。渲染器还会随对白压低音乐，听清接词和尾字后再定音量。若已在别处做好全片配乐音量，先用 `gain_db: 0`。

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
- 交付便携工程时，保留时间线、镜头表、来源、预剪素材、字体及其许可和字幕。打包副本把已去除私有路径的检查结果放在 `checks/`，排除 `reports/`、`renders/` 和 `.qiaocut/`。另附本 Skill 的 `scripts/renderer` 连同 MIT 许可。解压到新目录，用 `node renderer/render_project.js cut-v1 --profile final --validation full --json` 验证首次导出。渲染模块来自[向阳乔木 qiaomu-cut](https://github.com/joeseesun/qiaomu-cut-skill)，字体为 [Adobe 思源黑体](https://github.com/adobe-fonts/source-han-sans)，许可见 [LICENSE-font.txt](../assets/LICENSE-font.txt)。

## 提取成片音频

从最终 MP4 的 AAC 音轨直接复制 M4A，保留对白、现场声、音效与配乐。需要 MP3 时再转码。文件名注明版本，把纯配乐单独标明。以下两条校验命令的音频解码散列应相同。

```sh
V=cut-v1/renders/final.mp4
ffmpeg -n -v error -i "$V" -map 0:a:0 -vn -c:a copy cut-v1-mix.m4a
ffmpeg -n -v error -i "$V" -map 0:a:0 -vn -c:a libmp3lame -b:a 320k cut-v1-mix.mp3
ffmpeg -v error -i "$V" -map 0:a:0 -f hash -
ffmpeg -v error -i cut-v1-mix.m4a -map 0:a:0 -f hash -
```
