# Benchmark chi phí và caching — Module3/Class19

Mục 2 có replay 200 yêu cầu và cache tích hợp vào đường gọi model. Kết quả ban đầu
chạy offline; có thêm bộ chạy OpenAI thật khi bạn cho phép dùng key sẵn có.
Benchmark kiểm tra tái sử dụng kết quả và
ước tính chi phí; quality evaluation của mục 1 vẫn là bộ kiểm tra riêng.

## Chạy lại offline

Từ thư mục repo, dùng Python của `.venv`:

```powershell
python -m benchmarks.runner --output benchmarks/reports/latest
python -m pytest -q --basetemp .cache/pytest-local
python -m ruff check app evals tests benchmarks scripts ui
```

`report.md` tóm tắt ba chế độ; `report.json` giữ từng request, output, cache layer,
prompt/version, model, user, token breakdown, cost p50/p99, latency p50/p99,
nhóm theo feature/user và 10 semantic hits được chọn bằng seed 7 để review.
`replay.json` lưu đúng thứ tự dữ liệu đã chạy cùng hash. `benchmarks/dataset.py`
version hóa bộ sinh dữ liệu: 140 seeds + 40 exact repeats + 20 paraphrases.
Tổng workload gồm 140 intake, 30 revision, 30 planner; 5 user giả lập.
Ba chế độ dùng cùng input/prompt và database lạnh độc lập trong thư mục tạm.

Token dùng `cl100k_base` khi có vocabulary local. Chuẩn bị một lần bằng lệnh
dưới đây nếu cần tải vocabulary công khai; đây không phải model API:

```powershell
python scripts/prepare_cost_tokenizer.py
```

Nếu chưa tải, app dùng ước lượng UTF-8 bytes/4 và ghi tên phương pháp trong report.
Không tải vocabulary tự động lúc phục vụ request. `cl100k_base` không phải
tokenizer tính tiền của Gemini. Các phần system/template/context/history/question/
schema là ước lượng hỗ trợ phân tích, có thể chồng lấn, không cộng trực tiếp thành hóa đơn.

## Kết quả offline

| Chế độ | Lần sinh mô phỏng | Exact hits | Semantic hits | USD giả định |
|---|---:|---:|---:|---:|
| Không cache | 200 | 0 | 0 | 0.379922 |
| Exact | 160 | 40 | 0 | 0.293842 |
| Exact + semantic proxy | 140 | 40 | 20 | 0.264961 |

Các trường output được so sánh đồng nhất 100%; riêng semantic hit phải trả lại
`free_text_constraints` theo câu hỏi hiện tại. Chưa có người duyệt 10 mẫu này.
Giá giả định là $1/M input và $4/M output, không phải bảng giá Gemini.
Chi phí API thực tế bằng 0. Giảm chi phí sinh **ước tính** lần lượt khoảng
22.7% và 30.3% trên chính workload nhân tạo này, chưa trừ chi phí hosting.

Local cache có overhead SQLite/serialization và có thể chậm hơn heuristic.
Không dùng latency offline để tuyên bố Gemini chạy nhanh hơn. Proxy chỉ là
feature hashing từ vựng, chưa chứng minh hiệu quả của embedding thật. Threshold
0.93 là giá trị khởi đầu, chưa được hiệu chỉnh bằng model thật. Các paraphrases
được thiết kế cho thử nghiệm cơ chế, không đại diện traffic thực tế.

## Bật exact cache trong app

`.env.example` chứa đầy đủ biến; `.env` của bạn không bị tự sửa. Ví dụ local:

```dotenv
RESPONSE_CACHE_ENABLED=true
RESPONSE_CACHE_BACKEND=sqlite
RESPONSE_CACHE_PATH=.cache/responses.sqlite3
RESPONSE_CACHE_TTL=86400
SEMANTIC_CACHE_ENABLED=false
```

Khởi động lại backend sau khi đổi cấu hình. Mock LLM bypass model nên không có
response-cache hit ở đường heuristic; cache áp dụng khi gọi provider thật hoặc
Gemini evaluation adapter. Exact key gồm user, prompt name/version/nội dung/config,
model, tham số, response schema và toàn bộ rendered messages. Evidence, ngày tham
chiếu, lịch sử hoặc model thay đổi sẽ tạo key mới. Kết quả được validate schema khi
đọc; TTL hết hạn tạo miss. Lỗi cache chuyển sang provider đúng một lần; lỗi provider
không được cache hay tự gọi lại bởi tầng cache.

Cache hit có generation tokens/cost bằng 0 và không gọi model sinh. Đây khác với
cached input tokens của provider, vẫn có thể bị tính tiền. Telemetry tách hai loại.
Single-flight ngăn request exact đồng thời gọi provider nhiều lần trong **một process**;
chưa có distributed lock chống stampede giữa nhiều worker. Cache lưu nội dung local,
user ID phân vùng nhưng chưa phải danh tính được xác thực; cần auth trước public deployment.
SQLite và spend ledger phải đặt trên volume bền vững khi deploy nhiều phiên.

Redis là lựa chọn cấu hình khi có server, không cần đổi model pipeline:

```dotenv
RESPONSE_CACHE_BACKEND=redis
RESPONSE_CACHE_REDIS_URL=redis://127.0.0.1:6379/0
```

Backend dùng SET với EX và transaction để cập nhật index bounded 500 candidates/
namespace. Không thực hiện FLUSHALL. Docker daemon hiện chưa chạy nên đợt này
**chưa kiểm thử kết nối Redis thật**. Đối chiếu API:
[Redis SET](https://redis.io/docs/latest/commands/set/),
[redis-py transactions](https://redis.io/docs/latest/develop/clients/redis-py/transpipe/).

## Semantic cache và Gemini benchmark

Semantic cache mặc định tắt, chỉ xét intake đứng độc lập, context hiện tại rỗng,
tuyến đi/interests/pace khớp, từ vựng cho phép và context/prompt/model/user giống nhau.
Ngày, chữ số, phủ định, sửa/giữ lịch, ý định không nhận diện và tuyến mơ hồ sẽ bỏ qua.
Planner, giá live và revision chỉ dùng exact. Không tái sử dụng itinerary chỉ vì
câu hỏi gần nhau về embedding. TTL không đảm bảo thông tin giá ngoài hệ thống còn mới.

Live mode chỉ chạy khi chủ động gọi lệnh sau và có GEMINI_API_KEY. Không có fallback
sang OpenAI; max-model-calls dùng chung cho generation và embedding, pacing áp dụng
toàn đợt. Model ID có thể đổi bằng `--model` theo tài khoản của bạn.

```powershell
python -m benchmarks.runner --mode gemini --model gemini-3.5-flash-lite `
  --max-model-calls 600 --min-call-interval 6.1 --output benchmarks/reports/gemini
```

Embedding thật dùng `gemini-embedding-001`, task SEMANTIC_SIMILARITY, 768 dimensions:
[Gemini embeddings](https://ai.google.dev/gemini-api/docs/embeddings).
Điểm cosine và hit rate sẽ khác proxy. Live mode ghi usage sinh từ provider;
pricing chưa cấu hình vẫn là `null`, không chuyển thành 0. Embedding spend chưa
được định giá nên `net_cost_estimate_usd` là `null` ở exact+semantic live. So sánh
output live là agreement với baseline sinh trong cùng đợt, không phải ground truth.
Muốn kết luận tiết kiệm ròng cần thêm giá/usage embedding, review hits và quality eval.

## Chạy OpenAI thật

```powershell
python -m benchmarks.openai_runner --model gpt-5.4-mini-2026-03-17 `
  --workers 6 --max-model-calls 600 --max-usd 5 --min-call-interval 0.2 `
  --output benchmarks/reports/openai_live
```

Đọc key hiện có từ cấu hình, không ghi key vào output. Output phải là thư mục mới
để không trộn evidence với lần chạy trước. Bộ chạy không fallback sang mock,
không tự retry API, lưu `requests.jsonl` sau từng request và checkpoint report
sau mỗi phase. Hoàn thành seeds trước exact repeats và paraphrases để request
đồng thời không làm mất cơ hội hit do cache chưa được điền.

Đo usage thật từ generation lẫn `text-embedding-3-small` (768 dimensions), cộng
embedding spend vào net cost. Báo cáo phân biệt response-cache hit với cached
input discount của OpenAI. Cache local lạnh độc lập mỗi chế độ; không thể reset
prefix cache do OpenAI quản lý, nên thứ tự chạy có thể ảnh hưởng giá/latency.
Các p50/p99 là thời gian quan sát ở client với concurrency ghi trong report,
không chứa thời gian chờ semaphore. Monthly/Daily ledger của app không bị thay đổi;
benchmark có admission budget riêng, dùng chung cap calls và USD cho embedding/model.

Giá chuẩn đối chiếu ngày 2026-10-06: generation $0.75/M input, $0.075/M cached
input, $4.50/M output; embedding $0.02/M input. Nguồn:
[GPT-5.4 mini](https://developers.openai.com/api/docs/models/gpt-5.4-mini),
[text-embedding-3-small](https://developers.openai.com/api/docs/models/text-embedding-3-small),
[Embedding usage](https://developers.openai.com/api/reference/resources/embeddings/methods/create).
Đây là ước tính từ usage API và rates, chưa truy vấn hóa đơn/dashboard tài khoản.

`cache_hit_agreement` kiểm tra output hit với output gốc trong cùng scenario,
kèm kiểm tra echo câu hiện tại với semantic hit. `output_agreement` so với lần
sinh độc lập ở chế độ none có thể thấp hơn vì model tạo văn bản khác nhau; chỉ số
này không đồng nghĩa cache trả sai. Không coi agreement là quality certification;
review nội dung và grounding vẫn là việc riêng của evaluation.

## Ngân sách vận hành

`COST_BUDGET_ENABLED=true` bật admission budget theo user/ngày Asia/Bangkok,
độc lập ngân sách du lịch VND. `COST_DAILY_CAP_USD` là cap; monthly budget tạo
log/event cảnh báo một lần mỗi tháng ở 50/80/100%, không phải hard cap tháng.
Unknown model price chặn request trước khi gọi API. Cấu hình rates bằng
`LLM_PRICES_JSON` theo model; free-tier có thể đặt rate 0 khi đúng với tài khoản,
nhưng budget USD không thay thế rate limit/quota request của provider.

Ledger reserve trước khi gọi, settle theo usage sau khi gọi, transaction chống
vượt admission cap khi nhiều request cùng lúc. Request bị chặn trả HTTP 429;
SSE gửi error event trong stream. Cache hit không cần reserve generation spend.
Không có usage thì giữ toàn bộ reservation thành chi phí bảo thủ; không ghi 0.
Nếu process crash giữa reserve/settle, reservation còn giữ trong ledger; cần
đối soát thủ công theo usage provider, không tự reset để che chi phí chưa rõ.

Semantic cache tự bypass khi bật USD budget vì embedding spend chưa có admission
estimate đáng tin cậy. Khi tắt budget và bật semantic, telemetry ghi embedding
call riêng với chi phí chưa biết; tổng cost của run có embedding sẽ là `null`.
API/provider retries, hosting và search cost chưa nằm trong ledger. Các rates là
ước tính; cap admission không thay thế giới hạn thanh toán tại provider.

## Những việc còn cần bằng chứng thật

- Replay Gemini sau khi bạn muốn chạy API; review 10 semantic hits và các lỗi quality.
- Hiệu chỉnh threshold trên paraphrases và hard negatives thực tế, đo embedding spend.
- Kiểm thử Redis thật khi có server, rồi đo overhead/network latency và nhiều worker.
- Giữ cache mặc định tắt cho tới khi quality/cost thực tế đạt tiêu chí.

## Kết quả OpenAI thật — 2026-10-06

Đã chạy cùng 200 inputs ở ba chế độ, model snapshot `gpt-5.4-mini-2026-03-17`,
6 workers, không lỗi generation/embedding/cache. Dataset và prompt không đổi.

| Chế độ | Generation calls | Exact hits | Semantic hits | Generation USD | Embedding USD | Net USD |
|---|---:|---:|---:|---:|---:|---:|
| None | 200 | 0 | 0 | 0.2877975 | 0 | 0.2877975 |
| Exact | 160 | 40 | 0 | 0.2154060 | 0 | 0.2154060 |
| Exact + semantic | 160 | 40 | 0 | 0.2174625 | 0.0000258 | 0.2174883 |

Benchmark dùng 520 generation calls + 40 embedding calls = 560 API calls,
ước tính tổng $0.7206918. Có thêm 1 preflight nhỏ ($0.00081675) và 1 batch
embedding chẩn đoán ($0.0000258): cả đợt 562 API calls, ước tính $0.72153435.
Không truy vấn hóa đơn tài khoản; các số USD dựa trên usage trả về và rates chuẩn.

Exact giảm chi phí quan sát khoảng **25.15%** trên workload này. Cả 80 exact hits
của hai chế độ cache đều khớp output gốc trong cùng scenario. Provider cached input
tokens bằng 0 ở cả ba chế độ. Whole-output agreement giữa các lượt model độc lập
là 68–68.5% ở các chế độ cache, bị ảnh hưởng bởi cách diễn đạt/field extraction;
không dùng chỉ số này để tuyên bố 100% quality hay lỗi cache.

Latency p50/p99 quan sát: none 1603/7470 ms, exact 1526/6294 ms,
exact+semantic 1699/6606 ms. Đây là một lượt đo với 6 workers, chưa phải phân phối
độ trễ production hay bằng chứng thống kê về tăng tốc.

Semantic thực tế **không có hit bổ sung**, khác proxy offline. Batch chẩn đoán
20 cặp dùng embedding mới cho cosine **0.8747–0.9101**, tất cả dưới threshold 0.93.
Ngoài ra chỉ 11/20 seed outputs khớp strict guard; 9 còn lại khác biểu diễn
interests (ví dụ “ăn uống” thay vì “ẩm thực”) hoặc phân loại pace. Không giảm
guard để ép tạo hit. Không có semantic-hit sample để review trong đợt thật này.
Muốn bật semantic cần thống nhất biểu diễn field và hiệu chỉnh threshold bằng
positives/hard negatives thực tế; giữ semantic mặc định tắt hiện tại.

Raw evidence: `benchmarks/reports/openai_live/report.json`, `report.md`,
`requests.jsonl`, `replay.json`, `semantic_diagnostic.json`. Snapshot để lưu cùng
repo: [openai_live_v1.json](../benchmarks/baselines/openai_live_v1.json).
Suite sau khi thêm runner: **75 tests passed**, Ruff passed.

## Bằng chứng kiểm tra local — 2026-10-06

- Toàn bộ suite: **72 tests passed**, bao gồm cold-start service singleton,
  single-flight, semantic guards, TTL/version/context/user invalidation, ngân sách
  đồng thời, Gemini/OpenAI adapters và API 429.
- Ruff: `app evals tests benchmarks scripts ui` đều pass.
- Evaluation mục 1: `evals/reports/cost_cache_final.json`, **27/27 cases pass**;
  gate với `evals/baselines/deterministic_v1_pr.json`: **PASS**.
- Snapshot lưu trong [offline_v1.json](../benchmarks/baselines/offline_v1.json),
  có dataset/prompt/source hashes, tổng hợp từng chế độ và 10 mẫu audit tự động.
- Report đầy đủ local: `benchmarks/reports/latest/report.json`, `report.md`,
  `replay.json`. Thư mục reports được ignore; snapshot và manifest nằm trong repo.
