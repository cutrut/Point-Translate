# Point & Translate

Tra từ trên màn hình, chọn đoạn để dịch bằng DeepL. Kèm **Jitendex** (Nhật–Anh), **KRDICT EN** (Hàn–Anh) và **CC-CEDICT** (Trung–Anh); có thể nhập thêm ZIP từ điển trong tab **Reading**.

## Bản source: mỗi file dưới 25 MB

- Trong thư mục đã giải nén, mọi file đều nhỏ hơn **25.000.000 byte**. Các phần dữ liệu lớn có kích thước tối đa **24.000.000 byte**.
- `data/cjk.sqlite3` được chia thành **15** file `data/cjk.sqlite3.part001`…`part015`; `runtime/node.exe` thành **4** file `runtime/node.exe.part001`…`part004`.
- Giữ nguyên tất cả các phần và `split-assets.json`. Chạy `Check_And_Install.bat`, rồi `Start_Point_And_Translate.bat` như trước; **không cần ghép file thủ công**. Bản source vẫn cần Python 3.12 x64 và các thư viện trong `requirements.txt`.
- Lần đầu, app kiểm tra SHA-256 từng phần rồi tự ghép lại **đúng nguyên bản** ở ngoài thư mục source. Việc ghép không cần mạng. Từ điển và Node vẫn hoạt động như trước; không lược bỏ dữ liệu.
- Trên Windows, dữ liệu app ở `%LOCALAPPDATA%\PointTranslate\app`, Node đã ghép ở `%LOCALAPPDATA%\PointTranslate\cache\bundled-assets`. Các bản đã ghép có thể lớn hơn 25 MB; chúng không nằm trong folder source.
- Kiểm tra dữ liệu và giới hạn file: `py -3.12 split_assets.py --check`. Chuẩn bị riêng mà chưa mở app: `py -3.12 split_assets.py --prepare`.
- Khi tự thay từ điển hoặc Node trong source, chạy lại `py -3.12 tools/split_large_files.py` để tạo các phần và cập nhật checksum.

## Chạy trên Windows

- Mở **Point-Translate.exe**. Lần đầu của bản mới, CMD kiểm tra và cài thành phần còn thiếu; cần Internet. Những lần sau mở thẳng app.
- Cần Windows x64 và Snipping Tool/OneOCR tương thích. Nếu không có WinGet, cài Python 3.12 x64 có Tcl/Tk rồi mở lại EXE.
- Dịch DeepL cần **Chrome và Internet**. Giữ cửa sổ Chrome do app mở, chọn ngôn ngữ dịch trên DeepL.
- Thu nhỏ app khi đọc/chơi game. Có thể ghim biểu tượng **Point & Translate** từ cửa sổ hoặc Start menu.

## Phím mặc định

| Phím | Chức năng |
| --- | --- |
| `2` | Tra/dịch từ dưới con trỏ |
| Giữ `1`, rê chuột, thả | Dịch đoạn đã chọn |
| `Ctrl+C` | Copy từ đang được tô viền |
| Giữ `3`, rê chuột, thả | Copy các từ đã chọn |
| `F7` | Quét lại OCR |
| `F8` | Bật/tắt con trỏ ảo |
| `F9` | Tạm dừng/tiếp tục ứng dụng phía trước |
| `Esc` | Thoát |

Đổi phím trong app rồi **Save**. Với con trỏ ảo, dùng phím di chuyển đã cấu hình; mặc định `Alt` + phím mũi tên.

## Mã nguồn và xử lý lỗi

- Chạy source Windows: cài Python 3.12 x64, chạy `Check_And_Install.bat`, sau đó `Start_Point_And_Translate.bat`.
- `Point-Translate.exe --settings`: chỉ mở cài đặt. `--repair`: kiểm tra lại thành phần.
- Log EXE: `%LOCALAPPDATA%\PointTranslate\SingleExe\<mã-bản>\startup.log` và `setup.log`.
- Linux/macOS: xem [PORTABLE.md](PORTABLE.md). Giấy phép và nguồn từ điển: [THIRD_PARTY.md](THIRD_PARTY.md).
