# 独立云端播放检测

用户已确认设计。原采集仅修改为北京时间00:05；独立检测03:00全量、每6小时有效线路复测、采集成功后增量检测。

1. scripts/safe_proxy.py 校验全部DNS和重定向并改写HLS子资源；测试公网限制及请求头隔离。
2. scripts/validate.py 完整解析M3U与请求配置，实际FFmpeg视频解码并记录指标，分批并发、延迟复测、原子发布和空结果保护。
3. .github/workflows/validate.yml 使用标准ubuntu运行器，样本测试通过后运行完整检测。采集使用相同发布并发锁防止写入冲突。
4. validated/和validation-reports/分别保存有效订阅和脱敏报告。原始playlists不修改。
5. 验证已知有效/无效样本、运行真实Actions、检查自动提交和在线文件；仅凭真实记录报告成功。
