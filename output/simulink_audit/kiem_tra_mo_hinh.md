# Kiểm tra hai mô hình so sánh PD, PI, PID

Ngày kiểm tra: 16/11/2026.

## Phạm vi và cách kiểm chứng

Đã đọc trực tiếp các phần XML, toàn bộ khối điều khiển, đường nối và các hàm MATLAB nhúng của đúng hai file được cung cấp:

- [Mô hình có nhiễu](/home/tuyen/HocUTC/DK_robot/export_to_matlab6/export_to_matlab6/gui_cho_ae/compare_bdk.mdl).
- [Bản autosave không nhiễu](/home/tuyen/HocUTC/DK_robot/export_to_matlab6/export_to_matlab6/gui_cho_ae/compare_bdk_ko_nhieu.mdl.autosave).

Đối chiếu công thức quán tính, ma sát tương đương và cấu trúc điều khiển với giáo trình Chương 2, đặc biệt trang PDF 12-15 và 23. Đọc thêm script tham số trong cùng thư mục và phiên bản cùng tên ở thư mục cha.

Các số mô phỏng kiểm chứng bên dưới được **tái dựng độc lập từ phương trình và sơ đồ nối**, sử dụng tích phân RK3 và các trạng thái trễ tương ứng. Đây không phải kết quả chạy trực tiếp Simulink. Đã thử khởi chạy MATLAB R2025b trên các bản sao trong /tmp; phiên chạy chưa hoàn tất mô phỏng và đã được dừng. Không ghi đè các file gốc.

Tham số dùng trong tái dựng lấy từ `gui_cho_ae/xuat_Jii_Jeffi_Beffi.m`. Không đọc được Base Workspace của phiên MATLAB đang mở của người dùng; tuy vậy, kết quả tái dựng khớp sát các ảnh Scope đã gửi.

## Kết luận chính

Có cấu hình sai rõ ràng ở thành phần D của khớp 3. Các hiện tượng khớp 1 đang quan sát - PD gần trùng PID và PI có nhiễu tăng nhanh hơn, vọt lố thấp hơn - có thể tái tạo từ chính mô hình hiện tại, nên không phải bằng chứng dữ liệu Scope sai.

## 1. Thành phần D của khớp 3 bị đặt bằng 0

| Khối trong cả hai mô hình | Loại được chọn | Giá trị D thực tế | Điều khiển thực tế |
|---|---|---|---|
| `PID Controller18` | PD | `0` | P |
| `PID Controller9` | PID | `0` | PI |

Trong khi đó, script cùng thư mục khai báo `Kd_3 = 1` ở dòng 93. Biến này không được hai khối trên sử dụng.

Vị trí nguồn:

- Mô hình nhiễu: dòng [14946](/home/tuyen/HocUTC/DK_robot/export_to_matlab6/export_to_matlab6/gui_cho_ae/compare_bdk.mdl:14946) và [16602](/home/tuyen/HocUTC/DK_robot/export_to_matlab6/export_to_matlab6/gui_cho_ae/compare_bdk.mdl:16602).
- Bản autosave không nhiễu: dòng [8212](/home/tuyen/HocUTC/DK_robot/export_to_matlab6/export_to_matlab6/gui_cho_ae/compare_bdk_ko_nhieu.mdl.autosave:8212) và [9892](/home/tuyen/HocUTC/DK_robot/export_to_matlab6/export_to_matlab6/gui_cho_ae/compare_bdk_ko_nhieu.mdl.autosave:9892).

Nếu mục đích là so sánh đúng P-D và P-I-D, thay D bằng `Kd_3` trong hai khối rồi chạy và đánh giá lại. Chỉ tiêu cũ của khớp 3 hiện không thể coi là so sánh PD với PID đầy đủ.

## 2. PD và PID khớp 1 gần trùng là phù hợp tham số

[Script tham số cùng thư mục](/home/tuyen/HocUTC/DK_robot/export_to_matlab6/export_to_matlab6/gui_cho_ae/xuat_Jii_Jeffi_Beffi.m:84) đặt:

```matlab
Kp_1 = 60;
Kd_1 = 10;
Ki_1 = 0.02;
```

PD và PID dùng cùng Kp và Kd; PID chỉ thêm tích phân rất nhỏ. Với cấu trúc Parallel, tỷ số Kp/Ki bằng 3000 s. Do đó, trong cửa sổ 2 s, hai đường rất gần nhau là điều có thể dự đoán. Tái dựng độc lập của mô hình danh định cho góc cuối tại 2 s khoảng 21,99973 độ (PD) và 22,00094 độ (PID), chênh khoảng 0,00121 độ.

Đã truy vết Scope q1: ba đường được lấy đúng các nhánh PD, PI, PID; không phát hiện nối chung một tín hiệu rồi gán ba nhãn khác nhau.

Không nên tăng Ki chỉ để làm đường PID khác PD. Cần chọn bộ hệ số theo tiêu chí điều khiển và giới hạn cơ cấu chấp hành.

## 3. “Nhiễu” làm thay đổi động lực học hiệu dụng

Các hàm `Nhieu1` đến `Nhieu6` tính mô men dư gồm liên kết quán tính, Coriolis/ly tâm và trọng lực. Đây là phần động lực học phi tuyến bị lược bỏ khỏi các khớp độc lập danh định, chứ không chỉ là một nguồn nhiễu ngẫu nhiên cộng vào cùng đối tượng.

Cấu trúc biểu thức:

```text
d_i = ((J_ii(q) - J_ii_trung_binh)*qdd_i
       + sum_{j != i}(J_ij(q)*qdd_j) + Coriolis/ly_tam + G_i(q))/r_i
```

Số hạng đường chéo đã trừ quán tính trung bình; không phát hiện cộng trùng phần quán tính đó. Các hệ số Jeff, Beff và K trong script nhất quán với công thức mô hình khớp độc lập được cung cấp.

Tại cấu hình đầu q = 0, quán tính quy về motor khớp 1:

- Danh định: khoảng `2.859125e-4 kg.m^2`.
- Sau khi tính phần dư phi tuyến: khoảng `1.962061e-4 kg.m^2`.

Quán tính đầu nhỏ hơn là một nguyên nhân hợp lý khiến PI tăng nhanh hơn trong mô hình có phần dư. Hiện tượng này không chứng minh nhiễu luôn cải thiện điều khiển.

Ma trận quán tính đầy đủ tái dựng đối xứng và xác định dương tại cấu hình đầu và đích đã khảo sát. Đây là kiểm tra tại hai cấu hình, không phải chứng minh đúng toàn bộ không gian làm việc hay mọi hệ số động lực học.

## 4. Đối chiếu định lượng ảnh Scope

Khi dùng bước 0,001 s và đúng các mức High/Low tự nhận diện trong ảnh:

| PI khớp 1 | Tái dựng thời gian tăng | Ảnh Scope | Tái dựng vọt lố | Ảnh Scope |
|---|---:|---:|---:|---:|
| Không nhiễu | 51,841361 ms | 51,8414 ms | 24,375083% | 24,3750% |
| Có phần dư phi tuyến | 47,280161 ms | 47,2802 ms | 19,879357% | 19,8795% |

Chênh lệch rất nhỏ phù hợp việc High/Low trên ảnh bị làm tròn. Việc khớp cả thời gian tăng lẫn đỉnh và độ vọt lố củng cố rằng các phương trình và đường nối hiện tại tạo ra đúng hình dạng đáp ứng người dùng quan sát.

Các mức Scope đã dùng:

- Không nhiễu: Low = 0,1373; High = 22,1049.
- Có phần dư: Low = 0,1325; High = 22,1243.

Nếu tính vọt lố theo đúng giá trị đặt 22 độ thay vì High tự nhận diện, kết quả lần lượt khoảng 24,8160% và 20,4369% tại bước 0,001 s. Vì vậy, để so sánh các bộ điều khiển công bằng, nên cố định mức đầu/cuối hoặc dùng `stepinfo` với giá trị đầu và xác lập được chỉ định rõ.

## 5. Chuỗi nhớ/trễ khiến số đo phụ thuộc bước tính

Đường gia tốc hồi tiếp đi qua:

```text
Dynamics/Memory2 -> vector_theta*/Unit Delay -> Nhieu* -> Dynamics/Memory -> Sum11
```

Quan hệ mô men-gia tốc liên kết tức thời đã được xấp xỉ bằng quan hệ có trễ. Trong các khối Unit Delay, SampleTime đang để kế thừa `-1`. Không nên coi các khối trễ này là một cách xử lý vòng đại số không ảnh hưởng mô hình.

Kết quả kiểm tra độc lập, vọt lố tính theo giá trị xác lập cố định 22 độ:

| Trường hợp | Bước | Thời gian tăng 10-90% | Độ vọt lố |
|---|---:|---:|---:|
| Không nhiễu | 0,001 s | 52,2613 ms | 24,8160% |
| Không nhiễu | 0,0001 s | 52,2574 ms | 24,8308% |
| Có phần dư | 0,001 s | 47,5558 ms | 20,4369% |
| Có phần dư | 0,0001 s | 48,3370 ms | 19,4269% |

Xu hướng có phần dư nhanh hơn vẫn tồn tại, nhưng biên độ nhạy với bước tính hơn mô hình danh định. Cần kiểm tra hội tụ trực tiếp trong Simulink trước khi báo cáo nhiều chữ số thập phân. Đối với mô hình robot đầy đủ, phương án tự nhiên hơn là giải gia tốc từ ma trận quán tính đầy đủ ở cùng thời điểm; nếu giữ mô hình trễ, phải nêu rõ xấp xỉ này.

## 6. Bão hòa điện áp có, chống windup chưa có

Cả 18 nhánh đều có Saturation ngoài với giới hạn +/-48 V, sau PID và trước gain K. Trong PID, `LimitOutput=off`, `AntiWindupMode=none`, không có đường tracking/anti-windup ngoài được nối.

Như vậy, cơ cấu chấp hành có giới hạn điện áp nhưng các bộ PI/PID vẫn có thể tích lũy tích phân khi bị bão hòa. Đây là hạn chế thiết kế cần đánh giá, không phải bằng chứng đã gây sai kết quả khớp 1 với Ki rất nhỏ.

Nếu cần chống windup, có thể đặt giới hạn +/-48 V ngay trong khối PI/PID và chọn Clamping hoặc cấu hình Back-calculation phù hợp. [Tài liệu PID Controller của MathWorks](https://www.mathworks.com/help/simulink/slref/pidcontroller.html).

## 7. Hai script cùng tên dùng hai bộ tham số khác nhau

Các mô hình tham chiếu biến từ Workspace, không có InitFcn nạp script thông số được cấu hình trong các file đã đọc.

| Biến | `gui_cho_ae/xuat_Jii_Jeffi_Beffi.m` | `../xuat_Jii_Jeffi_Beffi.m` |
|---|---:|---:|
| Kp_1 | 60 | 70 |
| Kd_1 | 10 | 1 |
| Ki_1 | 0,02 | 0,8 |
| Kp_2 | 30 | 3 |

Các biến tên `Kp1` và `Kp_1` trong script cha cũng là hai biến khác nhau; các khối đang dùng dạng có dấu gạch dưới.

Nếu chạy script theo Current Folder hoặc PATH khác nhau, hoặc còn biến cũ trong Workspace, kết quả có thể thay đổi đáng kể dù không sửa sơ đồ. Cần thống nhất một script tham số và nạp rõ bằng đường dẫn đầy đủ trước mỗi phép so sánh.

## 8. So với sơ đồ giáo trình và cách chọn phép thử

Trong các trang PDF 15 và 23, thành phần D lấy từ vận tốc đo. Trong mô hình hiện tại, PID 1DOF lấy D theo sai số và lọc với N = 100. Đây là lựa chọn cấu trúc khác, có thể tạo quá độ đạo hàm khi đổi giá trị đặt. Nếu mục tiêu là bám đúng sơ đồ trong giáo trình, cần dùng nhánh D trên vận tốc hoặc PID 2DOF với trọng số đạo hàm của giá trị đặt bằng 0. [Tài liệu PID 2DOF của MathWorks](https://www.mathworks.com/help/simulink/slref/pidcontroller2dof.html).

Ở trạng thái nghỉ, khớp 1 không có thành phần trọng lực tĩnh trong biểu thức Nhieu1. Vì vậy riêng q1 không thể hiện rõ ưu thế khử tải tĩnh của PID so với PD. Nên xem thêm q2 và q3, đồng thời sửa cấu hình D khớp 3 trước khi kết luận về PD/PID ở khớp này.

Để đánh giá khả năng khử nhiễu ngoài riêng biệt, nên dùng cùng một mô hình đối tượng ở hai phép thử, cùng tham số, cùng quỹ đạo và điều kiện đầu; chỉ bật/tắt một mô men nhiễu ngoài xác định, ví dụ tác động sau khi đáp ứng đã ổn định. Ghi rõ vị trí, đơn vị, biên độ và thời điểm tác động.

## Thứ tự xử lý đề xuất

1. Thống nhất script thông số và chụp lại bộ biến thực tế được dùng.
2. Sửa `D=Kd_3` ở các khối PD/PID khớp 3 nếu đó là thiết kế dự kiến.
3. Kiểm tra bước 0,001; 0,0005; 0,0001 s trực tiếp trong Simulink, cùng thời gian mô phỏng và cùng ngưỡng đo.
4. Quyết định cấu trúc D theo giáo trình hay PID 1DOF, rồi chỉnh định riêng từng bộ điều khiển theo cùng yêu cầu.
5. Đánh giá bão hòa, anti-windup và phép thử tải ngoài trên cùng đối tượng.

Các kết quả kiểm chứng dạng máy đọc nằm trong [ket_qua_kiem_tra.json](/home/tuyen/bumperbot_ws/output/simulink_audit/ket_qua_kiem_tra.json); dữ liệu đường PI tái dựng trong `pi_reconstructed.npz`; hình đối chiếu trong `doi_chieu_pi.png`.
