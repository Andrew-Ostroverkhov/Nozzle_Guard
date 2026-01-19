import cv2
cap = cv2.VideoCapture(3)
for _ in range(10): cap.read()  # Нагреть
ret, f = cap.read()
cv2.imwrite('reference_nozzle.jpg', f)
cap.release()
