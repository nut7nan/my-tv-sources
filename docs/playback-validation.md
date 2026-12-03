# 云端直播播放检测

原采集每天北京时间00:05运行；检测每天03:00全量运行，09:00、15:00、21:00复测已有效线路；Daily IPTV成功后仅测新增或请求配置变化的线路。GitHub定时任务可能延迟。

Actions → Validate IPTV → Run workflow：full全量，valid有效线路复测，incremental增量，sample少量样本。每次执行前先运行安全测试与公开测试流成功/无效地址失败的解码验收。

原始playlists/保留。有效订阅位于validated/all.m3u及同名分类文件。检测报告位于validation-reports/latest.json、latest.md；state.json保存不含地址的检测状态。每条报告记录实际检查时间，复用结果有标记。异常、取消、空结果均不会以空总表覆盖上一次结果。

连接超时5秒、首帧8秒、单次总20秒；实际解码目标7.2秒，成功须至少7秒有效视频帧且FFmpeg无致命错误。并发8、每域名最多2；失败最多再测2次，间隔60秒。分128条批次执行，全量可能持续较长时间。仅解码至null输出，不落盘或转发视频文件；安全代理仅在当前运行器本机临时转送给FFmpeg。

只接收公开HTTP/HTTPS流；禁止内网、云元数据和混合公网/私网DNS，每跳重定向及HLS分片、密钥均检查并固定DNS结果。为避免绕过代理，仅支持安全白名单内的HLS、TS、MP4等格式，不支持DASH、UDP、RTSP、DRM。带私密认证头或明显令牌参数的线路跳过，原始库仍保留；不将它们写入有效订阅或日志。公开URL并不等于获得播放或再分发授权，请仅使用有权访问的地址，检测不会提供或绕过访问授权。

可在config/validation.json的external_sources添加公开M3U订阅，例如{"url":"https://example.org/public.m3u","category":"external","headers":{"User-Agent":"my-tv-sources"}}；示例地址不是实际直播源。单订阅最多2MB，安全检查同上。

仅使用公开仓库标准ubuntu-latest运行器，不使用付费运行器、缓存或视频工件。输出自动提交带[skip ci]，检测不监听push，workflow_run仅监听Daily IPTV，避免循环。检测任务以固定concurrency串行，发布通过pull --rebase处理采集同时提交，绝不添加原始playlists。

**检测结果仅代表GitHub Actions节点的网络播放情况，不代表中国大陆或你的APK的播放结果。** 成功表示检测窗口内解码成功，不保证全天在线。

公开仓库标准运行器免费说明：https://docs.github.com/en/billing/concepts/product-billing/github-actions
FFmpeg解码与progress参数：https://ffmpeg.org/ffmpeg.html
