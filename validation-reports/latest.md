# 直播源播放检测报告

**仅代表 GitHub Actions 节点网络，不代表中国大陆网络播放结果。**

- 检测时间（UTC）：2026-12-03T03:52:09.617080+00:00
- 检测节点：runnervm3lb7s
- 模式：full
- 原始频道：192；原始线路：2892；去重请求：2883
- 本轮检测：2883；有效：754；失败：2129；有效率：26.15%
- 新增：2883；恢复：0；失效：0
- 是否发布有效列表：True（未发布时保留原有效版本）

| 分类 | 有效线路 |
|---|---:|
| Cartoon-EN | 15 |
| Documentary-EN | 9 |
| Music-EN | 4 |
| Sports-EN | 10 |
| cctv | 237 |
| hmt | 92 |
| local | 240 |
| other | 151 |

## 失败原因

| 原因 | 数量 |
|---|---:|
| private_or_unsupported_request | 575 |
| decode_incomplete_or_error | 1301 |
| http_denied | 66 |
| first_frame_timeout | 152 |
| total_timeout | 35 |

详情见 latest.json；每条记录注明实际检查时间及是否复用了上次结果。
有效总表：[all.m3u](https://raw.githubusercontent.com/nut7nan/my-tv-sources/main/validated/all.m3u)
