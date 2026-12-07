# Linux 설치 (DEMO MODE) — NOT TESTED

> 개발·검증은 Windows 11에서만 수행했습니다. 아래 절차는 동일한 `scripts/demo.py`를 사용하지만 Linux 실기 검증은 하지 않았습니다.

## 1. 준비
```sh
# Rocky Linux 9 / RHEL 9
sudo dnf install -y python3.12 python3.12-pip
# Ubuntu 24.04
sudo apt install -y python3.12 python3.12-venv
# OpenCV 실행 라이브러리(필요 시)
sudo dnf install -y mesa-libGL glib2   # 또는 apt install libgl1 libglib2.0-0
```

## 2. 실행
```sh
unzip W-CONNECT-v1.0-festa.zip && cd W-CONNECT
chmod +x start-demo.sh
./start-demo.sh            # 브라우저: http://127.0.0.1:8000
./start-demo.sh --reset    # 데모 데이터 초기화
```
서버는 127.0.0.1에만 바인딩됩니다. 원격 PC에서 접속해야 하면 SSH 터널(`ssh -L 8000:127.0.0.1:8000 서버`)을 사용하십시오.

## 3. 서비스 등록(선택, systemd)
```ini
# /etc/systemd/system/wconnect.service
[Unit]
Description=W-CONNECT
After=network.target
[Service]
User=wconnect
WorkingDirectory=/opt/W-CONNECT
EnvironmentFile=/opt/W-CONNECT/.env
ExecStart=/opt/W-CONNECT/.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
Restart=on-failure
[Install]
WantedBy=multi-user.target
```
운영(APP_MODE=production) 설정은 [INSTALL_ENTERPRISE.md](INSTALL_ENTERPRISE.md) 참고.
