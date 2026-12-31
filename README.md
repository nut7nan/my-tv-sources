# 我的电视直播源

每天北京时间 **00:05**（UTC cron `5 16 * * *`，GitHub可能延迟）自动更新。

## 读取与分类

原有所有来源（包括DSJ）只匹配本次精简名单，按指定分类和顺序输出。同频道不同URL保留多线路、同URL去重，不再全量加入DSJ频道。名单保存在config/channel-order.json。原有来源中的BBC Earth、wild earth等15个指定国际频道按名单并入四个EN分类。

iptv-org 英语来源保留非音乐频道。美国、英国和加拿大列表按 config/country-channels.json 筛选，归入 Documentary-EN、Sports-EN、Cartoon-EN 和 General-EN。Music-EN 已停止采集。

## 订阅直链

|分类|原始文件链接|
|---|---|
|全部|https://raw.githubusercontent.com/nut7nan/my-tv-sources/main/playlists/all.m3u|
|央视|https://raw.githubusercontent.com/nut7nan/my-tv-sources/main/playlists/cctv.m3u|
|地方台|https://raw.githubusercontent.com/nut7nan/my-tv-sources/main/playlists/local.m3u|
|港澳台频道|https://raw.githubusercontent.com/nut7nan/my-tv-sources/main/playlists/hmt.m3u|
|国际频道|https://raw.githubusercontent.com/nut7nan/my-tv-sources/main/playlists/international.m3u|
|其他|https://raw.githubusercontent.com/nut7nan/my-tv-sources/main/playlists/other.m3u|
|Documentary-EN|https://raw.githubusercontent.com/nut7nan/my-tv-sources/main/playlists/Documentary-EN.m3u|
|Sports-EN|https://raw.githubusercontent.com/nut7nan/my-tv-sources/main/playlists/Sports-EN.m3u|
|Cartoon-EN|https://raw.githubusercontent.com/nut7nan/my-tv-sources/main/playlists/Cartoon-EN.m3u|
|General-EN|https://raw.githubusercontent.com/nut7nan/my-tv-sources/main/playlists/General-EN.m3u|

总表all.m3u包含所有分类。刷新APK订阅获取新列表。

## 来源

- CCSH/IPTV: https://raw.githubusercontent.com/CCSH/IPTV/refs/heads/main/live.m3u
- User IPv4 supplement: config/supplemental.m3u
- Guovin IPv4: https://guovin.github.io/iptv-api/ipv4.m3u
- Best-fan IPTV: https://raw.githubusercontent.com/best-fan/iptv-sources/main/cn_all_status.m3u8
- bang359/dsj: https://raw.githubusercontent.com/bang359/dsj/main/dsj.txt, https://raw.githubusercontent.com/bang359/dsj/main/dsjcs.txt, https://raw.githubusercontent.com/bang359/dsj/main/dsjcs1.txt, https://raw.githubusercontent.com/bang359/dsj/main/iphone.txt, https://raw.githubusercontent.com/bang359/dsj/main/ku9.txt, https://raw.githubusercontent.com/bang359/dsj/main/yc.txt
- cupid940322: https://raw.githubusercontent.com/cupid940322/iptv-playlist/main/china-local.m3u8
- cs3306: https://raw.githubusercontent.com/cs3306/IPTV-Sources/main/data/output/iptv_collection.m3u
- chaniug.github.io iptv-cn.m3u: https://chaniug.github.io/IPTV-Collector/iptv-cn.m3u
- iptv-org.github.io cn.m3u: https://iptv-org.github.io/iptv/countries/cn.m3u
- Open TV Atlas sports: https://iman-py.github.io/open-tv-atlas/playlists/eng/sports.m3u
- Open TV Atlas music: https://iman-py.github.io/open-tv-atlas/playlists/eng/music.m3u
- Open TV Atlas kids: https://iman-py.github.io/open-tv-atlas/playlists/eng/kids.m3u
- iptv-org English selected: https://iptv-org.github.io/iptv/languages/eng.m3u
- iptv-org countries selected: https://iptv-org.github.io/iptv/countries/us.m3u, https://iptv-org.github.io/iptv/countries/uk.m3u, https://iptv-org.github.io/iptv/countries/ca.m3u

## 英文频道发布门槛

每天重新汇总所有候选。Open TV Atlas 的 sports、music、kids 分别补充 Sports-EN、General-EN、Cartoon-EN，不受旧名单限制。四个英文分类（含 Documentary-EN）按分类、频道标识及名称合并，清晰度不同可合并，地区标识不同分开。完整 HTTP(S) 地址去重后至少 3 条才进入分类和总表；不足时保留历史编号，后续达标自动恢复。标有地区限制或非全天的地址也计入，数量不代表实播成功。新补充来源失败时跳过并记录。详见 reports/latest.json 的 english_selection。

## 线路整理规则

仅保留格式有效的 HTTP/HTTPS 地址，排除显式本地、私网地址及嵌入账号的地址，不执行 DNS 或实播检测。保留原始完整地址和固定编号。同频道同地址保留一条，优先保留带公开请求头的记录。英文分类仅从现有英语及美英加清单按同一台标识 tvg-id 补充备用线路，允许清晰度后缀不同，不合并地区版本。

上游 Geo-blocked（地区限制）、Not 24/7（非全天）写入 x-iptv-flags，在同频道内排后，避免误删唯一线路。公开的 User-Agent 和无查询参数的 Referer 写入 EXTINF 的 http-user-agent、http-referrer。旧版 APK 仍能读取两行格式，但不一定应用这些请求头。reports/latest.json 的 quality 统计新增备用线路、地区限制、非全天、请求头和二次去重数。

## 运行与限制

本地频道地区索引（历史快照，已停止每日更新）：[regional/index.json](regional/index.json)。

每条线路的 EXTINF 同时提供永久数字编号 source-id 和显示短码 source-code。1～999 保留原数字，从 1000 起按 A00～ZZZ、A000～ZZZZ 依次扩展，首位为 A～Z，其余位采用 0～9、A～Z 的 36 进制。旧版应用仍可读取数字编号。编号按分类和完整播放地址分配，删除后保留占用记录，地址恢复时沿用原编号。

Actions → Daily IPTV → Run workflow 可手动运行。每个来源30秒超时、12MB上限，必需来源失败或英语名单完全无匹配则保留上次完整列表并记录失败。补充来源失败时跳过并写入 supplemental_failures。部分频道缺失时报告missing，下次重试，不用相似频道替代。reports/latest.json记录来源过滤、重复及分类数量。

仅schedule及workflow_dispatch触发，contents: write最小权限，自动提交[skip ci]避免循环。列表合并不代表视频可播放；地域、鉴权、播放器及运营商可能影响播放。公开链接与上游代码许可证不等于逐流授权，请在相应许可范围内使用。
