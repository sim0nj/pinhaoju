# 拼好剧 · pinhaoju

**让不同视频里的人聊起来。** 拼好剧是一个 Codex 视频剪辑 Skill。你提供本地视频，告诉 Codex 想让谁接谁的话。它会从原片里找台词和动作，剪成一段有字幕、有声音的新故事。

[第一次安装](#安装到-codex) · [准备素材](#准备素材) · [剪第一版](#剪第一版) · [看完怎么改](#看完怎么改)

## 为什么做拼好剧

起初，我只想让 Codex 挑首抖音热歌，剪条卡点视频。后来刷到[无聊的政哥《这个就是爱情》](https://www.douyin.com/video/7638950695655181578)，几个原本不在同一场戏里的人，居然能你一句我一句地聊下去。

我拿《喜人奇妙夜》试了几版。两句台词有个词能对上，听起来却像各说各的。每句又剪得差不多长，该抢话的地方慢了，该看表情的地方一闪就过。

我想要的效果是**每句都接得上，整件事却越聊越离谱**。每次改片，都要翻台词、找反应镜头、调停顿。我把这几步写成了 Skill。现在你可以先说想让谁误会什么，让 Codex 从素材里找出几组问答，听过再挑一组剪成片。

## 《皇上，请先挂号》 · 41 秒

这次换了三部电视剧和一个小品。打开声音，留意第 6 秒的叫号和第 17 秒的回头。

https://github.com/user-attachments/assets/bee0597e-a088-4991-8547-703e33da5683

- **第 6 秒，叫号。** 甄嬛说“皇上九五之尊”，广播接“请 95 号”。把原剧里早了八秒多的起身镜头挪到这里，皇上就像听懂了叫号，站起来还顺手拉上了甄嬛。
- **第 17 秒，回头。** 医生问“你以为医院是你家开的啊？”配乐停了，镜头留给雍正 0.48 秒。他一回头，康熙才接“是朕的”。多了这一眼，康熙就像是雍正叫来替他答话的。

<details>
<summary>示例用了哪些素材？</summary>

演员原声来自《甄嬛传》《康熙王朝》《了不起的儿科医生》和《轻轻松松喜剧节》里的《总裁请就诊》。两次叫号用的是 macOS 系统语音“婷婷”。

</details>

想剪出类似效果，装好后在 Codex 里输入 `$pinhaoju`，说清楚**用哪些素材、谁误会了哪句话、接下来做了什么**。具体切在哪一秒，可以交给 Codex 对照原片找。

```text
用 $pinhaoju 把素材里的宫廷剧和医院片段剪成 40 秒左右的喜剧。
把“九五之尊”听成“95 号”，叫到号时切回皇上起身。
吵架时让人抢话，关键回答前留个反应。保留演员原声，只有叫号可以用系统语音。
```

## 安装到 Codex

第一次用，把下面这段发给 Codex。已经装过的可以直接去[准备素材](#准备素材)。

```text
用 $skill-installer 安装 https://github.com/sim0nj/pinhaoju
Skill 在仓库根目录（--path . --name pinhaoju）。
安装后用 Python 3 运行安装目录下的 scripts/edit.py doctor，告诉我还缺哪些工具。
```

输入 `$pinhaoju` 能选到「拼好剧」就可以调用了。如果没出现，重启 Codex 再试。详见 [Codex 的 Skill 使用说明](https://developers.openai.com/codex/skills/)。

**导出前看一下环境检查结果。** 本地渲染需要 Python 3.10+、Node.js、ffprobe，以及支持 libass 字幕和 libx264 编码的 FFmpeg。如果检查没通过，可以接着说“帮我补齐缺少的工具，用同一个 Python 环境重新检查并剪片”。

<details>
<summary>也可以用 Git 手动安装或更新（macOS / Linux）</summary>

两种安装方式选一种。首次手动安装时在终端运行以下命令。

```sh
P="${CODEX_HOME:-$HOME/.codex}/skills/pinhaoju"
git clone https://github.com/sim0nj/pinhaoju.git "$P"
python3 "$P/scripts/edit.py" doctor
```

通过 Git 安装的用户可用 `git -C "$P" pull --ff-only` 更新。手动下载时请保留整个目录，包括脚本、字体和示例。如果系统 FFmpeg 缺少字幕滤镜，可在当前 Python 虚拟环境里用 `python3 -m pip install imageio-ffmpeg` 补充 FFmpeg，仍需另装 ffprobe。详见[环境准备](references/tools.md#准备)。

</details>

## 准备素材

用 Codex 打开项目文件夹，把要剪的原片放进 `素材/`。文件名可以自定。下面的例子只用 `相亲.mp4` 和 `面试.mp4` 就能开始。

```text
我的短片/
  素材/
    相亲.mp4
    面试.mp4
    相亲.srt
  参考.mp4
  配乐.wav
```

| 文件 | 怎么用 |
| --- | --- |
| 原片 | 提供能播放、有对白的视频。只有一部电影也可以，从不同场景里找问答。仓库不附带示例节目的原片。 |
| 字幕或转录（可选） | 支持 SRT、VTT 和 Whisper JSON。没有字幕时，可先让 Codex 查内嵌字幕或本地转录工具。两者都没有时，提供带时间码的台词也行。 |
| 参考片（可选） | 用来听哪里抢话、哪里停顿、音乐何时进出。告诉 Codex 是否也允许使用其中的画面或声音。 |
| 配乐（可选） | 要用指定歌曲，另附可用音频。只想保留现场原声，直接说“不要配乐”。 |

## 剪第一版

**有故事想法时**，把下面的文件名和情节换成你自己的，发给 Codex。它会帮你写剪辑单，无需手写 JSON。

```text
用 $pinhaoju 把「素材」里的「相亲.mp4」和「面试.mp4」剪成 30 秒左右的横屏短剧。
一个人以为在相亲，另一个人以为在面试。前两句都说得通，最后才揭晓误会。
只用原片里说过的话。找不到合适的回答就换一组问答，不要配音。
保留原声，加中文字幕。导出 MP4、完整混音 M4A 和可继续修改的工程。
```

**还没有故事想法？** 先让 Codex 选对白。

```text
用 $pinhaoju 先看「素材」文件夹，找三组能隔空接话的原句。
每组列出谁问、谁答、出自哪个文件的哪一秒，以及最后能接什么动作。先别导出。
```

选好后接着说“用第二组剪 20 秒，先给我一版带声音的预览”。

## 看完怎么改

在同一个对话里，指出**保留什么、改哪一处、希望看到什么变化**。比如上一版的面试官太早露馅，可以接着说。

```text
保留第一版，另存第二版。开头两句别动。
面试官说话时先切到相亲对象的表情，把简历藏到最后一秒再露出来。
揭晓前留半秒，给观众看清对方的反应。字幕也别提前说破。
```

| 想调什么 | 可以直接这样说 |
| --- | --- |
| 台词接不上 | “保留第一个问题，换一句能正面回答它的原声。先给我听两种接法。” |
| 说话时想切画面 | “医生说‘外面那么多人排队看病’时，声音继续，画面切到满朝文武。” |
| 每句都一样快 | “争起来时让两人抢话。到最后一句先停半拍，让我看清对方的表情。” |
| 想跟参考片的节奏 | “先听「参考.mp4」在哪儿停乐、哪儿切回对白。照这个节奏重剪素材目录里的视频，不要用参考片的画面和声音。” |
| 想换题材 | “把小时候和今年回家的两段录像接起来，让妈妈今天的动作回答我小时候的问题。保留笑声，不加旁白。” |

## 拿到成片和音频

让 Codex 给出实际文件路径。比如工程叫 `cut-v1`，就可以在 `cut-v1/renders/final.mp4` 看成片，在 `cut-v1/renders/final.jpg` 找到封面。要继续改片，保留整个工程目录和原片。

想单独听成片里的声音，可以直接追问。

```text
从第二版最终 MP4 直接提取完整混音，给我 M4A，保留对白、现场声、音效和配乐。
如果有独立的纯配乐文件，也单独给我。
```

## 进阶用法

<details>
<summary>手头还没有视频，先试试检查剪辑节奏</summary>

用 Python 3.10+ 就能检查仓库中的剪辑单。以下命令只读取时间安排，不会生成视频。

```sh
P="${CODEX_HOME:-$HOME/.codex}/skills/pinhaoju"
python3 "$P/scripts/pace.py" "$P/assets/dialogue.json"
python3 "$P/scripts/pace.py" "$P/assets/example.json"
python3 "$P/scripts/pace.py" --map "$P/assets/encore.json"
```

[三个小品拼出一场求婚](assets/example.json)把四句对白剪进 5.04 秒里。中间那句“啊，那倒不是”只占 0.68 秒，紧接着就是“我想向她求婚”。[双副歌案例](references/encore.md)演示对白、舞段和停乐如何交替。

</details>

<details>
<summary>已有 plan.json，手动渲染和提取音轨</summary>

进入剪辑单所在目录，确保原片路径相对 `plan.json` 有效。选一个尚未使用的工程名，以下以 `cut-v1` 为例。

```sh
P="${CODEX_HOME:-$HOME/.codex}/skills/pinhaoju"
python3 "$P/scripts/edit.py" build plan.json cut-v1
python3 "$P/scripts/edit.py" render cut-v1 --profile final
ffmpeg -n -v error -i cut-v1/renders/final.mp4 -map 0:a:0 -vn -c:a copy cut-v1-mix.m4a
```

可参考[两段自录视频的剪辑单](assets/dialogue.json)。按这份示例拍摄时，`past.mp4` 和 `now.mp4` 分别至少需要 6.4 秒和 6.8 秒，均需带音轨。换素材后要核对原声、切点和字幕。

</details>

- [接话与节奏](references/story.md) · 跨剧喜剧、悬疑、访谈和家庭录像怎么选句。
- [本地剪辑工具](references/tools.md) · 查字幕、写剪辑单、调音乐、查音画同步和打包工程。

渲染模块来自向阳乔木的 [qiaomu-cut](https://github.com/joeseesun/qiaomu-cut-skill)，使用 [MIT 许可](scripts/renderer/LICENSE)。随附的 Adobe 思源黑体使用 [SIL Open Font License 1.1](assets/LICENSE-font.txt)。发布成片前，请确认片源和音乐的使用授权。
