import cv2, time
cap = cv2.VideoCapture("http://192.168.1.11:8080/video")
t = time.time(); n = 0
while time.time() - t < 10:
    ok, frame = cap.read()
    if not ok: print("READ FAILED"); break
    n += 1
print("frame size:", frame.shape, " fps:", n/10)