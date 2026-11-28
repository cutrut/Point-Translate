# Point & Translate 5.11.0

Trỏ chuột vào chữ trên màn hình và nhấn **2** để tra từ ngay cạnh con trỏ.
Ứng dụng dùng cho game, visual novel, menu và các phần mềm Windows không cho
chọn hoặc sao chép chữ. OneOCR đọc màn hình ngay trên máy. Từ điển đi kèm nhận
diện từ **Nhật, Trung, Hàn** khi offline; DeepL dịch online qua một cửa sổ Chrome
riêng.

[English](README.md) · [Thay đổi](CHANGELOG.md) · [Kiểm thử](TESTING.md)

## Ngôn ngữ được hỗ trợ và cách xác định từ

| Văn bản nguồn | Cách chọn từ | Hỗ trợ và giới hạn |
| --- | --- | --- |
| Tiếng Nhật | Tra từ điển kết hợp quy tắc biến đổi từ tiếng Nhật | Hiện hiragana và romaji cùng nghĩa từ điển. Tên riêng lạ và từ nhiều cách đọc vẫn có thể nhận sai. |
| Tiếng Trung giản thể và phồn thể | So khớp từ điển | Chọn rõ tiếng Trung nếu văn bản chỉ có chữ Hán khiến chế độ tự động nhận nhầm. |
| Tiếng Hàn | Tra từ điển kết hợp quy tắc biến đổi từ tiếng Hàn | Có từ điển Hàn–Việt đi kèm. |
| Các tiếng khác, gồm tiếng Anh và tiếng Việt | Dùng ô từ OCR và tách theo dấu cách | Vẫn chọn chữ và gửi DeepL được ở mức cơ bản, nhưng app không dùng từ điển để xác định từ của các tiếng này. |

**Chỉ tiếng Nhật, Trung và Hàn được hỗ trợ nhận diện từ bằng từ điển.** Việc
DeepL dịch được một ngôn ngữ không có nghĩa app cũng nhận diện được đầy đủ từ
trong ngôn ngữ đó. Với những tiếng còn lại, app coi ô từ OCR / dấu cách là ranh
giới thay vì phân tích từ vựng hoặc hiểu nghĩa cả câu.

**Tự nhận diện nguyên từ ghép tiếng Việt hiện chưa hoạt động.** Dấu cách trong
tiếng Việt có thể ngăn giữa các tiếng thuộc cùng một từ. Ví dụ, trỏ vào `học sinh`
có thể chỉ chọn `học` hoặc `sinh`, thay vì nhận ra cả từ `học sinh`. Vì vậy chức
năng tự chọn đúng nguyên từ không dùng ổn định với tiếng Việt. Các từ ghép hoặc
cụm từ có dấu cách trong những tiếng khác cũng có giới hạn tương tự. Có thể giữ
**1**, quét qua các phần muốn chọn rồi thả để dịch thủ công cả cụm. Giữ **3**
và quét tương tự để chỉ copy cả cụm, không gửi DeepL. Đổi giao diện
sang tiếng Việt không bổ sung khả năng tách từ tiếng Việt.

Chọn **Tự động / Tiếng Nhật / Tiếng Hàn / Tiếng Trung** trong **Điều khiển →
Nhận diện từ**. Chế độ tự động dựa vào kana và Hangul; với menu chỉ có chữ Hán,
chọn tiếng cụ thể nếu bị nhận nhầm. Tiếng nguồn trong game, tiếng giao diện và
cặp ngôn ngữ dịch trong DeepL là các thiết lập độc lập.

Lõi tra từ dùng Translator gốc của Yomitan. Các file nay mang tên riêng của dự
án: `dictionary_bridge.py`, `dictionary_worker.mjs`, `dictionary_database.mjs`,
`vendor/dictionary_engine/`. Thông tin tác giả, nguồn gốc và giấy phép vẫn giữ
trong [THIRD_PARTY.md](THIRD_PARTY.md) và `licenses/`. Việc đổi tên không thay
thuật toán hoặc tự xếp hạng lại kết quả của lõi.

## Từ điển đi kèm và tra offline

Gói này có **4 bộ từ điển**, cùng cơ sở dữ liệu SQLite đã dựng sẵn:

| Bộ từ điển | Ngôn ngữ | Dòng mục từ |
| --- | --- | ---: |
| Jitendex | Nhật | 437.367 |
| KRDICT VI | Hàn → Việt | 91.481 |
| STDICT | Hàn | 850.429 |
| CC-CEDICT | Trung | 203.537 |

Số dòng gồm các biến thể cách viết / cách đọc, không phải số từ vựng duy nhất.
Cơ sở dữ liệu khoảng 669 MB trước khi nén. Bản Windows kèm Node.js; không cần
cài extension hoặc Node riêng. Bản Windows nhúng cả Python và thư viện.
Chrome cùng bộ máy OneOCR phù hợp là thành phần riêng cho từng tính năng.

Khi tra, nghĩa từ điển hiện trước rồi mới đến bản dịch DeepL mới. Tiếng Nhật có
hiragana và romaji theo dạng chữ đang thấy:
`学校 → がっこう → gakkou`, `食べました → たべました → tabemashita`.
Không có cách đọc đáng tin cậy thì app để trống, không tự bịa cách đọc chữ Hán.
Các ứng viên khác giữ thứ tự của lõi. Tra từ điển không phải hiểu nghĩa cả câu:
`今日は` có thể ưu tiên lời chào, hoặc một mục từ hiếm có thể đứng trước động từ
đang được dùng. Khi di chuyển trong một từ đã xác định, app dùng lại phạm vi đó.
Từ mơ hồ, tên lạ và lỗi OCR vẫn có thể chọn sai ranh giới. Nếu OCR chỉ cung cấp
một ô rộng, tọa độ từng chữ bên trong được nội suy, không phải vị trí đo chính xác.

Mở **Điều khiển → Nhận diện từ → Từ điển** để:

- Tra offline và cuộn xem đầy đủ nghĩa, nguồn.
- Xem tên các bộ đã cài cùng số lượng mục.
- Thêm từ điển **Nhật / Trung / Hàn dạng ZIP Yomitan/Yomichan v3** mà không cần
  giải nén. Chọn đúng tiếng nguồn; có thể ưu tiên bộ mới.
- Hủy lượt nhập chưa hoàn tất. App dùng giao dịch dữ liệu nên bộ đang có được
  giữ nguyên nếu nhập lỗi hoặc bị hủy.

Hỗ trợ ngân hàng mục từ, định nghĩa dạng văn bản có cấu trúc, tần suất / cách đọc,
nhãn và ngân hàng chữ Hán. Chưa hiển thị ảnh hoặc phát âm thanh nhúng trong từ
điển. App từ chối bộ trùng tên, định dạng không hỗ trợ hoặc ZIP lỗi. Nhập bộ lớn
chạy nền. Sau khi nhập thành công, thường áp dụng được ngay; nếu lõi không tải
lại được, cửa sổ sẽ yêu cầu khởi động lại. Các bộ tự thêm được lưu riêng trong
`data/custom.sqlite3`.

## Bản Windows: chỉ một application

ZIP release chứa đúng **một file `Point-Translate.exe`**. Giải nén rồi bấm đúp
trên Windows 10/11 x64. App nhúng **CPython 3.12.10, Tcl/Tk, các gói Python,
Node và cả bốn bộ từ điển**. Không cần cài Python, chạy BAT, pip hay bộ cài
PowerShell.

Lần đầu có cửa sổ chuẩn bị dữ liệu trong lúc bung từ điển offline. Dữ liệu được
lưu tại `%LOCALAPPDATA%\PointTranslate\app`; cập nhật vẫn giữ phím, ngôn ngữ UI,
từ điển tự thêm và phiên Chrome. Bundle tự quản lý các file runtime tạm.

Cửa sổ Điều khiển mở độc lập với OCR và Chrome. OCR dùng bộ khớp nhau gồm
`oneocr.dll`, `oneocr.onemodel`, `onnxruntime.dll` trong Snipping Tool đã cài,
hoặc `%USERPROFILE%\.config\oneocr`. Nếu chưa có, tab **Thành phần** hiện lỗi,
nút **Thử lại OCR** và nút mở Snipping Tool trong Store. Cửa sổ từ điển vẫn dùng
được. Các file OCR của Microsoft và Chrome chưa được nhúng. Muốn dùng DeepL,
cài Chrome, giữ cửa sổ Chrome riêng mở, chọn tiếng dịch và tự hoàn tất xác minh
nếu có.

Bản này thay bộ tự giải nén lỗi của 5.10 bằng app PyInstaller nhúng Python.
**Chưa xác nhận khởi động EXE, hook phím và OCR trên Windows thật.** Kiểm tra
cấu trúc bundle trên Linux không chứng minh app chạy được trên từng máy Windows.

### Chạy hoặc phát triển từ mã nguồn

ZIP mã nguồn riêng vẫn có các launcher và công cụ phát triển. Giải nén đầy đủ,
rồi chạy:

```bat
Check_And_Install.bat
Start_Point_And_Translate.bat
```

Chỉ mở cài đặt: `Start_Point_And_Translate.bat settings`.
Cài gói thủ công: `py -3.12 -m pip install --user -r requirements.txt`.
Các đầu vào và lệnh dựng EXE được ghi trong
[tools/WINDOWS_BUILD.md](tools/WINDOWS_BUILD.md).

## Ngôn ngữ giao diện

**Cài mới luôn mặc định tiếng Anh**, không phụ thuộc tiếng của Windows.
Chọn ở **Interface language / Ngôn ngữ giao diện**, phía trên cửa sổ điều khiển:

English · Tiếng Việt · 日本語 · 简体中文 · 한국어 · Español · Français · Deutsch

Lựa chọn được lưu vào `ui_settings.json`. Nhãn, tab, cửa sổ từ điển và thông báo
trạng thái đổi mà không cần khởi động lại, không bỏ những phím đang sửa chưa lưu.
Đổi giao diện không dịch lại nội dung từ điển, không thay tiếng nhận diện OCR
hoặc cặp ngôn ngữ dịch trong DeepL. Thông báo chẩn đoán kỹ thuật và lỗi hệ thống
bên dưới có thể vẫn dùng tiếng Anh.

## Phím mặc định

| Phím / thao tác | Chức năng |
| --- | --- |
| Di chuột lên chữ | Khoanh từ được nhận diện |
| **2** | Tra và dịch từ |
| Giữ **1**, quét qua từ rồi thả | Dịch phần đã gom |
| **Ctrl+C** | Copy từ đang được khoanh |
| Giữ **3**, quét qua các từ rồi thả | Chỉ copy phần đã gom, không dịch |
| **F7** | Quét OCR lại |
| **F8** | Bật / tắt con trỏ ảo riêng |
| **Alt trái** + mũi tên | Di chuyển con trỏ ảo từng bước |
| **F9** | Tạm dừng / tiếp tục ứng dụng phía trước |
| **Esc** | Thoát Point & Translate |

**Ctrl+C copy đúng chữ đang thấy trên màn hình**, không lấy từ gốc trong từ điển,
cách đọc hoặc bản dịch. App chỉ nhận tổ hợp này khi có từ đang được khoanh. Khi
không có từ khoanh, hoặc đang sửa trong cửa sổ điều khiển/từ điển, Ctrl+C vẫn để
ứng dụng đang dùng xử lý bình thường. Copy xong có thông báo ngắn. Chọn để copy
có cùng cách sắp thứ tự, bỏ trùng và nối chữ CJK như chọn để dịch; không gửi phần
đã chọn tới DeepL.

Phím **giữ để chọn và copy** đổi được trong cài đặt. Các phím đã lưu từ bản cũ
được giữ nguyên. Nếu `3` đang gán cho thao tác khác, app cấp một phím trống cho
thao tác copy mới; xem trong điều khiển hoặc chọn Mặc định rồi Lưu để dùng bố cục mới.

Đổi phím trong **Thao tác** hoặc **Con trỏ**. Bấm nút phím, nhấn rồi thả phím mới,
sau đó bấm **Lưu**. Bấm lại hoặc chuyển cửa sổ để hủy. Mỗi thao tác nhận một phím;
không gán cùng phím cho hai thao tác. Khi cửa sổ điều khiển đang có focus, các
phím tắt tạm ngưng, trừ phím tiếp tục ứng dụng đã tạm dừng. **Thu nhỏ** giữ app
chạy; đóng cửa sổ điều khiển sẽ thoát. Nếu gán phím `Pause` cho thao tác giữ, bấm
một lần để bắt đầu, bấm lại để dừng.

Con trỏ ảo phù hợp khi game ẩn hoặc khóa chuột. Game vẫn tự điều khiển con trỏ
thật và camera của nó.

**F9 tạm dừng một tiến trình Windows**, không dừng cả cây tiến trình hoặc máy
chủ online. Nhấn lại để tiếp tục đúng tiến trình đó, kể cả sau Alt-Tab. Tiến trình
giám sát riêng khôi phục nó khi app thoát bình thường hoặc tiến trình chủ bị
thoát đột ngột. Windows hoặc anti-cheat có thể chặn quyền truy cập; lỗi hiện ở
cửa sổ điều khiển / CMD. Cần thử từng game. Khả năng tạm dừng Elden Ring chưa
được kiểm chứng trên Windows trong bản này.

## Cập nhật và dữ liệu được lưu

Đóng app cũ trước khi cập nhật. Bản một EXE giữ thiết lập và từ điển tự thêm tại
`%LOCALAPPDATA%\PointTranslate\app`. Nếu chuyển từ bản mã nguồn/BAT, mở EXE
một lần rồi đóng lại, sau đó chép
`keybindings.json`, `word_settings.json`, `ui_settings.json`, `BotChromeProfile/`
và `data/custom.sqlite3` từ app cũ đã đóng sang thư mục làm việc trên nếu muốn giữ thiết lập và từ điển tự
thêm. Dữ liệu nhúng không kèm cấu hình cá nhân, hồ sơ trình duyệt hay cơ sở dữ
liệu từ điển tự thêm. Không ghi đè cơ sở dữ liệu tự thêm bằng file khác. Đóng app
cũ trước khi chuyển SQLite để dữ liệu WAL được ghi xong. Cache bản dịch cũ không
còn được dùng.

- `keybindings.json`: các phím tắt.
- `word_settings.json`: chế độ nhận diện từ Nhật / Hàn / Trung.
- `ui_settings.json`: ngôn ngữ giao diện; không có file thì dùng tiếng Anh.
- `BotChromeProfile/`: phiên Chrome riêng của DeepL.
- `data/cjk.sqlite3`: từ điển đi kèm.
- `data/custom.sqlite3`: các bộ tự nhập.

App có thể dùng lại kết quả tra từ điển cục bộ để phản hồi nhanh. **Không lưu
hoặc tái dùng bản dịch DeepL:** mỗi lượt xóa đầu vào / đầu ra cũ và yêu cầu bản
dịch mới. Chỉ thao tác dịch mới gửi chữ tới DeepL. **Ctrl+C và chọn để copy giữ
chữ trên máy**, không gửi DeepL. OCR và từ điển chạy trên máy.

## Khi gặp lỗi và tình trạng kiểm thử

- **App lỗi lúc khởi động:** xem lỗi tại
  `%LOCALAPPDATA%\PointTranslate\app\startup-error.log`. EXE đã nhúng Python.
  Riêng bản mã nguồn báo lỗi setup trong CMD.
- **Thiếu bộ máy OneOCR:** trình kiểm tra tìm trong Snipping Tool và có thể đề
  nghị cài / cập nhật qua Microsoft Store. Nếu cài tay, đặt đúng bộ x64 gồm
  `oneocr.dll`, `oneocr.onemodel`, `onnxruntime.dll` vào
  `%USERPROFILE%\.config\oneocr\`, rồi kiểm tra lại.
- **Thiếu module, worker hoặc bản dịch giao diện:** mở lại EXE để phục hồi file
  lõi bị thiếu. Nếu chạy mã nguồn, giải nén lại đầy đủ gói mã nguồn.
- **DeepL không trả lời:** kiểm tra cửa sổ Chrome, bước xác minh và tiếng dịch.
  Nếu không xóa được đầu ra cũ, app bỏ kết quả đó thay vì dùng lại.
- **Game không hiện overlay:** thử Borderless Windowed. **Hearts of Iron IV
  (HOI4) là trường hợp đã biết không tương thích.** Không mặc định mọi game đều
  dùng được overlay.
- **Chọn sai từ:** kiểm tra chất lượng OCR và ngôn ngữ nhận diện. Từ ghép tiếng
  Việt và các cụm có dấu cách chịu giới hạn bên trên; thêm từ điển CJK không mở
  hỗ trợ tách từ cho các tiếng này.

Xem [TESTING.md](TESTING.md) để biết kiểm tra tự động và danh sách cần thử trên
Windows. Hook bàn phím Windows, OneOCR thật, Chrome/DeepL và độ tương thích game
vẫn cần kiểm thử trực tiếp; test mã nguồn đạt không chứng minh các phần đó đã chạy.

## Mã nguồn và giấy phép

Gói mã nguồn đầy đủ gồm cùng dữ liệu / runtime, cộng công cụ phát triển và test.
Chạy Python: `py -3.12 -m unittest discover -s tests -v`.
Để so với bản JS tham chiếu độc lập, chạy `npm ci --prefix tests`, rồi
`runtime\node.exe tests\engine_parity.mjs`.

GPL-3.0-or-later; giữ thông báo MIT của dự án gốc và giấy phép thành phần khác.
Xem [LICENSE](LICENSE) và [THIRD_PARTY.md](THIRD_PARTY.md).
