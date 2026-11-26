# Caro Game

## 1. Cài đặt

Cài đặt các thư viện cần thiết từ file `requirements.txt`:

```bash
pip install -r requirements.txt
```

## 2. Khởi chạy chương trình

Chạy lệnh sau để khởi động trò chơi:

```bash
python main.py
```

## 3. Cấu hình trò chơi

Tại màn hình chính, người chơi có thể thiết lập trò chơi thông qua 3 khu vực cấu hình:

- **Người chơi 1:** Lựa chọn giữa người chơi thực (Human) hoặc một bot AI tương ứng.
- **Người chơi 2:** Lựa chọn giữa người chơi thực (Human) hoặc một bot AI tương ứng.
- **Cấu hình bàn cờ:** Thiết lập kích thước bàn cờ và số lượng quân cờ liên tiếp cần có để giành chiến thắng.

### Cấu hình bổ sung khi cả hai người chơi đều là bot

Nếu cả hai người chơi đều được thiết lập là bot AI, chương trình sẽ hiển thị thêm 2 tùy chọn:

- **Số lần mô phỏng:** Thiết lập số lượng ván đấu được thực hiện trong quá trình mô phỏng.
- **Thay đổi người chơi đi trước:** Lựa chọn có luân phiên người chơi đi trước giữa các ván đấu hay không.

## 4. Giao diện trong trò chơi

Giao diện khi bắt đầu ván đấu được chia thành hai khu vực chính:

- **Khu vực bên trái:** Hiển thị bàn cờ và trạng thái các quân cờ.
- **Khu vực bên phải:** Hiển thị thông tin và thống kê hiện tại của từng người chơi.

Ngoài ra, ở góc dưới bên phải có 3 tùy chọn:

| Tùy chọn | Chức năng |
|---|---|
| **Restart** | Quay trở lại màn hình chính để thiết lập và bắt đầu ván đấu mới. |
| **Exit** | Thoát khỏi chương trình. |
| **Save Report** | Lưu báo cáo thống kê của ván đấu hiện tại. |

## 5. Dữ liệu mô phỏng và thống kê

Khi cả hai người chơi đều là bot AI, sau khi quá trình mô phỏng kết thúc, chương trình sẽ tự động tạo một thư mục mới bên trong `game_logs/`.

Thư mục này lưu trữ dữ liệu thống kê của quá trình mô phỏng, bao gồm:

- **Thống kê tổng thể:** Tổng hợp kết quả của các ván đấu, thể hiện hiệu suất của từng bot.
- **Chi tiết từng nước đi:** Ghi lại toàn bộ quá trình chơi của cả hai người chơi trong từng ván đấu.

Các dữ liệu này giúp người dùng theo dõi, phân tích và so sánh hiệu quả hoạt động của các thuật toán AI.

## 6. Cam kết về tính liêm chính học thuật

Trong quá trình thực hiện dự án, nhóm em có sử dụng các công cụ AI để hỗ trợ xây dựng giao diện đồ họa (GUI), đảm bảo tiến trình chơi diễn ra ổn định và hỗ trợ xuất dữ liệu thống kê một cách sạch sẽ, rõ ràng.

Đối với các thuật toán tìm kiếm trên cây, nhóm em chỉ sử dụng AI như một công cụ hỗ trợ tìm hiểu kiến thức lý thuyết và nguyên lý hoạt động. Toàn bộ phần mã nguồn triển khai các thuật toán này đều do các thành viên trong nhóm em tự nghiên cứu và thực hiện.