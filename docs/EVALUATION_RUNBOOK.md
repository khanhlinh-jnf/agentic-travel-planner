# Evaluation: chạy, đọc kết quả và cập nhật baseline

Phạm vi: Module3/Class18, áp dụng cho travel planner. Dataset có 50 case seed,
30 deterministic, 45 quality, giao nhau giữa hai nhóm. PR subset deterministic
có 27 case. Dataset vẫn `draft`: agent đã review; human review và quality
calibration là các bước riêng.

## Kiểm tra offline

Chạy tại thư mục repo, trong PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pytest -q --basetemp evals/reports/pytest_local
.\.venv\Scripts\python.exe -m ruff check app evals tests scripts ui
.\.venv\Scripts\python.exe -m evals.runner --lane deterministic --pr-subset --output evals/reports/pr_candidate
.\.venv\Scripts\python.exe -m evals.gate evals/reports/pr_candidate.json --baseline evals/baselines/deterministic_v1_pr.json
```

Gate exit `0` là pass, `1` là fail. Runner luôn lưu report, kể cả khi một case
thất bại; exit thành công của runner không thay thế exit của gate.

## Tạo lại baseline và kiểm chứng regression

```powershell
.\.venv\Scripts\python.exe -m evals.experiment --lane deterministic --output-dir evals/reports/final_experiment
```

Lệnh này chạy full suite **3 lần độc lập**, tạo baseline full và PR, rồi chạy
một negative control qua API/MCP: cố tình bỏ lọc giờ bay bằng override chỉ tồn
tại trong evaluation. Report phải phát hiện các case bay sau 18h chọn sai
chuyến, và gate phải chặn. Đây là kiểm chứng workflow regression; nó không
thay thế thí nghiệm làm xấu prompt trên model thật.

Baseline được lưu trong `evals/baselines/`, có thể đưa vào Git. Raw reports
nằm trong `evals/reports/` và được gitignore. Baseline PR được trích từ từng
full run: các case dùng user identity riêng, memory được cô lập theo run.

Fixture v2 nằm ở `evals/fixtures/v2/`, có SHA-256 và chuyến SGN–DAD 19:20 để
kiểm tra constraint. Fixture v1 và dữ liệu demo cũ được giữ nguyên. Nếu demo
không có chuyến đạt constraint, app chuyển `needs_human`; không tự chọn
chuyến vi phạm. Khi đổi fixture, phải tăng version và thiết lập baseline mới.
`.gitattributes` cố định line endings của dataset/fixtures được hash, để
checkout trên Windows và Linux không tạo SHA-256 khác nhau cho cùng snapshot.

Ngày đánh giá cố định `2026-09-17` trong dataset, áp dụng cho cả intake và
validation. Giá/ngày bay của mock là dữ liệu mô phỏng. Ngày chạy report vẫn
là timestamp thật. Memory evaluation dùng thư mục tạm, không đọc/ghi memory
người dùng. A/B và remote prompt registry bị tắt để thí nghiệm tái lập được.

## Quality bằng Gemini

Người dùng đã chọn Gemini free tier. Thêm `GEMINI_API_KEY` vào `.env` ở máy
của bạn; không gửi key qua chat hoặc commit. Model mặc định:
`gemini-3.5-flash-lite`. Nếu tài khoản dùng model khác, chỉ định `--sut-model`
và `EVAL_JUDGE_MODEL` theo model ID có quyền truy cập.

Smoke nhỏ, tối đa 10 API call (app + judge cộng chung):

```powershell
.\.venv\Scripts\python.exe -m evals.runner --lane quality --sut-provider gemini --planner-version 1 --limit 2 --judge --max-judge-calls 2 --max-model-calls 10 --output evals/reports/gemini_smoke
```

Toàn bộ quality, với hạn mức và pacing có thể cấu hình:

```powershell
.\.venv\Scripts\python.exe -m evals.runner --lane quality --sut-provider gemini --planner-version 1 --judge --max-judge-calls 50 --max-model-calls 180 --no-judge-cache --output evals/reports/quality_v1
.\.venv\Scripts\python.exe -m evals.runner --lane quality --sut-provider gemini --planner-version 2 --judge --max-judge-calls 50 --max-model-calls 180 --no-judge-cache --output evals/reports/quality_v2
.\.venv\Scripts\python.exe -m evals.compare evals/reports/quality_v1.json evals/reports/quality_v2.json --output evals/reports/prompt_comparison.md
```

Các lệnh Gemini chạy cùng API/graph/provider workflow với adapter model chỉ
bật trong evaluation. OpenAI bị vô hiệu trong adapter; không có fallback sang
OpenAI. `--max-model-calls` giới hạn tổng generation + judge, mặc định 180;
`--min-call-interval` mặc định 6.1 giây. Không chuyển sang paid provider khi
hết quota. Free quota và billing tier do tài khoản Google quyết định; token
usage vẫn được ghi nhận, giá chưa cấu hình được đánh dấu unpriced.

Judge có rubric tuyệt đối, temperature 0, schema JSON và model ID trong report.
Gemini chấm output Gemini vẫn có thể có self-preference bias; cần người
spot-check các output và điểm số. `--no-judge-cache` buộc chấm lại để đo noise.
Case bắt buộc chấm nhưng thiếu judgment sẽ fail, thay vì được tính pass.

Sau khi so sánh v1/v2, chọn phiên bản rồi chạy 3–5 lần **cùng** config:

```powershell
.\.venv\Scripts\python.exe -m evals.experiment --lane quality --planner-version 2 --repeats 3 --output-dir evals/reports/quality_baseline
```

Nếu quota miễn phí không đủ cho một phiên, chạy từng lần vào các thời điểm
khác nhau rồi dùng `python -m evals.baseline report1.json report2.json report3.json
--output evals/baselines/quality_v2_full.json`. Không dùng cached judge output
để kết luận variance bằng 0. Không hạ expected behavior/threshold chỉ để xanh.

## Đọc report và áp dụng gate

JSON có output từng lượt, assertions và lỗi; Markdown hiển thị lý do fail cùng
actual output. Metadata ghi dataset hash, fixture hashes, prompt hashes/version,
model/provider, case IDs, ngày đánh giá và source hash; source hash bao gồm code
chưa commit. So sánh bị từ chối nếu khác dataset, fixture, clock, lane, model,
judge/rubric hoặc tập case. Candidate được đổi prompt version để đo regression.

Baseline có mean, sigma của overall và từng slice. Tolerance ít nhất 0.02,
được tăng khi variance quan sát được yêu cầu. Critical slices có trong suite
phải pass 100%. Gate kiểm tra mất slice, giảm coverage, lỗi chạy và judge thiếu.
Baseline noise cao cần được review; không tự promote prompt theo điểm tổng.

GitHub workflow `evaluation.yml` chạy test/lint, PR subset và gate với baseline
được lưu trong repo; report được đưa vào Actions summary/artifact. Cần cấu hình
required check trên GitHub để check đỏ thực sự chặn merge. Manual quality
workflow cần repository secret `GEMINI_API_KEY`, mặc định 5 case, không cần
OpenAI secret. Chưa bật lịch chạy tự động tiêu thụ free quota.

## Những điều còn cần bằng chứng ngoài offline

- Chạy quality thật, so sánh prompt v1/v2, tạo baseline lặp không dùng judge cache.
- Người dùng review dataset/expected và spot-check judge trước khi freeze.
- Cố tình làm xấu prompt trên model thật, xác nhận slice regression bị gate chặn.
- Chạy workflow trên GitHub và cấu hình branch protection; local test không chứng minh thiết lập server.

Tài liệu model và structured output được đối chiếu với Google:
[Gemini models](https://ai.google.dev/gemini-api/docs/models),
[Structured output](https://ai.google.dev/gemini-api/docs/structured-output),
[API pricing](https://ai.google.dev/gemini-api/docs/pricing).
