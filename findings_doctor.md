# 医生端 E2E Bug 排查报告
发现条目数：15
| 严重度 | 页面 | 描述 | 截图 | 日志 |
|---|---|---|---|---|
| OK | Login | Doctor login redirects to dashboard | 01_doctor_dashboard_after_login_10906.png | - |
| OK | API/patient/schedules | date_from query returned 200 | - | - |
| OK | Setup | Created confirmed appointment #350 for doctor-edge-9njpqxtg@example.com | - | - |
| INFO | Dashboard | New appointment may not appear instantly (auto-refresh is 30s) | - | - |
| OK | DashboardSync | Dashboard shows 就诊中 after starting consultation | 02_dashboard_after_start_consultation_10910.png | - |
| OK | NormalPrescription | Submitted normal prescription #74 | 04_after_submit_normal_10916.png | - |
| OK | NormalReview | Normal prescription review outcome=NORMAL | 05_normal_review_result_10927.png | - |
| OK | BlockReview | Block prescription correctly BLOCKED | 07_blocked_review_result_10949.png | - |
| OK | DebateContent | Review page shows agent debate content | 07_blocked_review_result_10949.png | - |
| OK | ReopenEcho | Previous diagnosis/chief/exam/drugs echoed after reopen | 08_reopen_form_echo_10952.png | - |
| OK | ResubmitReview | Resubmitted prescription outcome=NORMAL | 10_resubmit_review_result_10967.png | - |
| OK | HistoryPreserve | Old prescription review history preserved in API and UI | 11_history_preservation_10969.png | - |
| INFO | Console | Captured 33 console/page errors | - | [debug] [vite] connecting... [debug] [vite] connected. [info] %cDownload the React DevTools for a better development experience: https://react.dev/link/react-devtools font-weight:bold [debug] [vite] c |
| INFO | Cleanup | Patient user doctor-edge-9njpqxtg@example.com left in DB (no delete endpoint) | - | - |
| INFO | Cleanup | Patient user doctor-edge-wjk9ytpq@example.com left in DB (no delete endpoint) | - | - |

## 截图目录
`/home/sujinsheng/projects/Ai-Clinic-System/tests/screenshots/doctor_edge`
