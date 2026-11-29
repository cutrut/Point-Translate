# Point & Translate

Tra từ trên màn hình, chọn đoạn để dịch bằng DeepL. Kèm **Jitendex** (Nhật–Anh), **KRDICT EN** (Hàn–Anh) và **CC-CEDICT** (Trung–Anh); có thể nhập thêm ZIP từ điển trong tab **Reading**.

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

## Build EXE

Cần Python 3, Pillow, pefile và Zig 0.13.0. Từ thư mục `launcher`, chạy:

```sh
python build_launcher.py /path/to/Point-Translate-Source.zip --output dist/Point-Translate.exe --zig /path/to/zig --work build
```

EXE nhúng nguyên bản ZIP đầu vào; mã nguồn và giấy phép được giải nén cùng app.
