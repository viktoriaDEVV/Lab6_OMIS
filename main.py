from abc import ABC, abstractmethod
from datetime import datetime, timedelta
from enum import Enum
from typing import List, Dict, Optional, Any, Callable
from uuid import uuid4


# ======================
# Domain Enums
# ======================

class DeviceType(Enum):
    WEARABLE = "wearable"
    FALL_SENSOR = "fall_sensor"
    BLOOD_PRESSURE_MONITOR = "blood_pressure_monitor"
    GLUCOMETER = "glucometer"
    SMART_SCALE = "smart_scale"
    DOOR_SENSOR = "door_sensor"
    MOTION_SENSOR = "motion_sensor"


class AlertLevel(Enum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class AlertStatus(Enum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    ESCALATED = "escalated"


class DeviceStatus(Enum):
    ONLINE = "online"
    OFFLINE = "offline"
    ERROR = "error"
    LOW_BATTERY = "low_battery"
    MAINTENANCE = "maintenance"


# ======================
# Domain Value Objects
# ======================

class AuthInfo:
    def __init__(self, token: str, issued_at: datetime, expires_in: int):
        self.token = token
        self.issued_at = issued_at
        self.expires_in = expires_in

    def is_valid(self) -> bool:
        return datetime.utcnow() < self.issued_at + timedelta(seconds=self.expires_in)


class ContactInfo:
    def __init__(self, phone: str, email: str, emergency_contact: str):
        self.phone = phone
        self.email = email
        self.emergency_contact = emergency_contact


# ======================
# Model Domain Entities
# ======================

class Measurement:
    def __init__(self, source: 'Device', timestamp: datetime, values: Dict[str, float]):
        self.id: str = str(uuid4())
        self.source = source
        # Добавлено поле source - ссылка на объект класса Device.
        # Это необходимо, так как в системе мониторинга здоровья важно не только измерение,
        # а ещё тип устройства, для того чтобы корректно интерпретировать полученные данные
        # (поставить правильный диагноз и т.д.)
        self.timestamp = timestamp
        self.values = values

    def __repr__(self):
        return f"<Measurement id={self.id} from={self.source.id}>"


class Device:
    def __init__(self, device_id: str, device_type: DeviceType, firmware_version: str):
        self.id = device_id
        self.type = device_type
        self.firmware_version = firmware_version
        self.status = DeviceStatus.ONLINE
        self.patient: Optional['Patient'] = None  # Добавлено для двунаправленной связи с Patient

    def read(self) -> Measurement:
        now = datetime.utcnow()
        sample_values = {
            "hr": 72.0,
            "spo2": 98.0,
            "temp": 36.6,
            "accel_x": 0.0,
            "accel_y": 0.0,
            "accel_z": 1.0
        }
        return Measurement(source=self, timestamp=now, values=sample_values)

    def configure(self, config: Dict[str, Any]) -> None:
        pass
        # В диаграмме в качестве параметра передаётся какой-то объект класса Config,
        # который не реализован нигде в отчёте, так что реализация функции опущена.


class Prescription:
    def __init__(self, medication: str, schedule: str):
        self.id: str = str(uuid4())
        self.medication = medication
        self.schedule = schedule
        self.confirmed = False


class Reminder:
    def __init__(self, patient: 'Patient', prescription: Prescription, due_time: datetime):
        self.id: str = str(uuid4())
        self.patient = patient
        self.prescription = prescription
        self.due_time = due_time
        self.sent = False
        # Добавлены поля prescription и sent, так как исходя из одного из сценариев использования
        # системы в отчёте по ЛР 1 (Сценарий напоминания. Пожилой человек получает сигнал
        # о необходимости приёма лекарства, система фиксирует факт подтверждения.)
        # Необходима ссылка на лекарство, которое надо принять,
        # и переменная sent для фиксации факта подтверждения получения напоминания

    def send(self, interface: 'BaseView') -> None:
        interface.show_push(f"Напоминание: примите {self.prescription.medication}")
        self.sent = True

    def mark_confirmed(self) -> None:
        self.prescription.confirmed = True


class Alert:
    def __init__(self, patient: 'Patient', level: AlertLevel, reason: str):
        self.id: str = str(uuid4())
        self.patient = patient
        self.level = level
        self.reason = reason
        self.status = AlertStatus.PENDING
        self.created_at = datetime.utcnow()
        # Здесь добавлено поле status и метод mark_confirmed.
        # status - отслеживать стадию обработки тревоги
        # mark_confirmed - безопасно и семантично подтвердить тревогу
        # (например, медсестра увидела уведомление о тревоге и подтвердила)
        # escalate - выполнить критические действия при бездействии

    def mark_confirmed(self) -> None:
        self.status = AlertStatus.CONFIRMED

    def escalate(self) -> None:
        self.status = AlertStatus.ESCALATED


class AnalyticsRecord:
    def __init__(
        self,
        patient: 'Patient',
        risk_score: float,
        features: Dict[str, float],
        inference: str
    ):
        self.id: str = str(uuid4())
        self.patient = patient
        self.risk_score = risk_score
        self.features = features
        self.inference = inference


class Patient:
    def __init__(self, patient_id: str, name: str, birth_date: datetime, contact: ContactInfo):
        self.id = patient_id
        self.name = name
        self.birth_date = birth_date
        self.contact = contact
        self.devices: List[Device] = []
        self.prescriptions: List[Prescription] = []
        self.alerts: List[Alert] = []
        # Добавлено поле alerts. И методы добавления в списки

    def add_device(self, device: Device) -> None:
        device.patient = self
        self.devices.append(device)

    def add_prescription(self, prescription: Prescription) -> None:
        self.prescriptions.append(prescription)

    def add_alert(self, alert: Alert) -> None:
        if alert.patient != self:
            raise ValueError("Alert must belong to this patient")
        alert.patient = self
        self.alerts.append(alert)

    def acknowledge_reminder(self, reminder: Reminder) -> None:
        reminder.mark_confirmed()


class Hub:
    def __init__(self, hub_id: str, ip: str):
        self.id = hub_id
        self.ip = ip
        self.local_buffer: List[Measurement] = []
        self.patient: Optional[Patient] = None
        # Добавлено поле patient с ссылкой на пациента, так как по одному из основных сценариев системы,
        # хаб собирает данные с датчиков, хранит в облаке и отправляет уведомления родственникам,
        # и для этого необходима ссылка на пациента, чтобы знать чьим родственникам отправлять.
        # Optional значит, что при инициализации объекта хаба необязательно,
        # что он будет сразу связан с пациентом — это можно настроить позже.
        self.devices: List[Device] = []
        # Добавлены методы удаления и добавления устройств.

    def add_device(self, device: Device) -> None:
        if device not in self.devices:
            self.devices.append(device)

    def remove_device(self, device_id: str) -> None:
        for i, dev in enumerate(self.devices):
            if dev.id == device_id:
                self.devices.pop(i)
                break

    def preprocess(self, measurement: Measurement) -> bool:
        if not measurement.values:
            return False
        if any(v < 0 for v in measurement.values.values()):
            return False
        self.local_buffer.append(measurement)
        return True

    def sync_to_cloud(self) -> List[Measurement]:
        data = self.local_buffer.copy()
        self.local_buffer.clear()
        return data


# ======================
# Controllers Layer
# ======================

class ApiController(ABC):
    @abstractmethod
    def handle_request(self, req: Dict[str, Any]) -> Dict[str, Any]:
        pass

    @abstractmethod
    def authenticate(self, token: str) -> Optional[AuthInfo]:
        pass


class PatientController(ApiController):
    def __init__(self, database: 'Database'):
        self.db = database

    def get_patient(self, patient_id: str) -> Optional[Patient]:
        return self.db.query(f"SELECT * FROM patients WHERE id = '{patient_id}';")

    def update_patient(self, patient_id: str, data: Dict[str, Any]) -> bool:
        # Update logic
        return True

    def list_devices(self, patient_id: str) -> List[Device]:
        patient = self.get_patient(patient_id)
        return patient.devices if patient else []  # Исправлено: paired_devices → devices

    def handle_request(self, req):
        pass

    def authenticate(self, token):
        pass


class DeviceController(ApiController):
    def __init__(self, message_broker: 'MessageBroker', hub_controller: 'HubController'):
        self.broker = message_broker
        self.hub_ctrl = hub_controller

    def register_device(self, payload: Dict[str, Any]) -> str:
        dev = Device(payload["id"], DeviceType(payload["type"]), payload["firmware"])
        self.broker.publish("device/registered", dev.id)
        return dev.id

    def receive_measurement(self, payload: Dict[str, Any]) -> bool:
        # Assume payload includes device_id and values
        device = Device(payload["device_id"], DeviceType.WEARABLE, "1.0")
        measurement = Measurement(
            source=device,
            timestamp=datetime.fromisoformat(payload["timestamp"]),
            values=payload["values"]
        )
        self.hub_ctrl.ingest_measurement(measurement)
        return True

    def update_firmware(self, device_id: str) -> bool:
        # Trigger OTA update
        return True

    def handle_request(self, req):
        pass

    def authenticate(self, token):
        pass


class HubController(ApiController):
    def __init__(self, database: 'Database'):
        self.db = database
        self.hubs: Dict[str, Hub] = {}

    def sync_from_hub(self, payload: Dict[str, Any]) -> bool:
        hub_id = payload["hub_id"]
        measurements = [Measurement(
            source=Device(m["device_id"], DeviceType.WEARABLE, "1.0"),
            timestamp=datetime.fromisoformat(m["timestamp"]),
            values=m["values"]
        ) for m in payload["measurements"]]
        for m in measurements:
            self.ingest_measurement(m)
        return True

    def get_hub_status(self, hub_id: str) -> Dict[str, Any]:
        hub = self.hubs.get(hub_id)
        return {"online": bool(hub), "buffer_len": len(hub.local_buffer) if hub else 0}

    def ingest_measurement(self, measurement: Measurement) -> None:
        # Associate with patient if hub known
        pass

    def handle_request(self, req):
        pass

    def authenticate(self, token):
        pass


class AlertController(ApiController):
    def __init__(self, notification_controller: 'NotificationController'):
        self.notif_ctrl = notification_controller

    def create_alert(self, payload: Dict[str, Any]) -> Alert:
        patient = Patient(payload["patient_id"], "N/A", datetime(1950, 1, 1), ContactInfo("", "", ""))
        alert = Alert(patient, AlertLevel(payload["level"]), payload["reason"])
        self.notif_ctrl.dispatch(alert)
        return alert

    def acknowledge_alert(self, alert_id: str) -> bool:
        # Update status
        return True

    def escalate_alert(self, alert_id: str) -> bool:
        # Trigger emergency call
        alert = Alert(None, AlertLevel.CRITICAL, "Escalated")
        self.notif_ctrl.call_emergency(alert)
        return True

    def handle_request(self, req):
        pass

    def authenticate(self, token):
        pass


class AuthController(ApiController):
    def __init__(self, auth_service: 'AuthService'):
        self.auth_service = auth_service

    def login(self, credentials: Dict[str, str]) -> AuthInfo:
        return self.auth_service.issue_token(credentials["user"])

    def logout(self) -> bool:
        return True

    def refresh_token(self, token: str) -> AuthInfo:
        return self.auth_service.validate_token(token)

    def handle_request(self, req):
        pass

    def authenticate(self, token):
        pass


class NotificationController:
    def __init__(self, notification_service: 'NotificationService'):
        self.service = notification_service

    def send_push(self, notification: Dict[str, Any]) -> None:
        self.service.push(notification)

    def send_sms(self, notification: Dict[str, Any]) -> None:
        self.service.sms(notification)

    def call_emergency(self, alert: Alert) -> None:
        self.service.call({
            "to": alert.patient.contact.emergency_contact,
            "message": f"КРИТИЧЕСКОЕ СОБЫТИЕ: {alert.reason}"
        })

    def dispatch(self, alert: Alert) -> None:
        msg = {"title": "Оповещение", "body": alert.reason, "patient_id": alert.patient.id}
        self.send_push(msg)
        if alert.level == AlertLevel.CRITICAL:
            self.call_emergency(alert)


# ======================
# View Layer
# ======================

class BaseView(ABC):
    @abstractmethod
    def render(self, context: Dict[str, Any]) -> None:
        pass

    @abstractmethod
    def validate_input(self, data: Dict[str, Any]) -> bool:
        pass


class MobileAppView(BaseView):
    def render(self, context):
        print(f"[Mobile] Rendering: {context}")

    def validate_input(self, data):
        return "user_id" in data

    def show_push(self, notification: str):
        print(f"[📱 PUSH] {notification}")

    def render_for_small_screen(self):
        pass


class VoiceInterface(BaseView):
    def render(self, context):
        self.speak(str(context))

    def validate_input(self, data):
        return "audio" in data

    def speak(self, text: str):
        print(f"[🔊 Голос] {text}")

    def listen(self) -> str:
        return "принято"


class PatientProfileView(BaseView):
    def render(self, context):
        pass

    def validate_input(self, data):
        return True

    def render_profile(self, patient: Patient):
        print(f"Профиль: {patient.name}, ID: {patient.id}")

    def show_medications(self, prescriptions: List[Prescription]):
        for p in prescriptions:
            print(f"💊 {p.medication} по расписанию {p.schedule}")


class AlertListView(BaseView):
    def render(self, context):
        pass

    def validate_input(self, data):
        return True

    def render_alerts(self, alerts: List[Alert]):
        for a in alerts:
            print(f"[{a.level.value}] {a.reason} → {a.status.value}")

    def filter_by_level(self, level: AlertLevel, alerts: List[Alert]) -> List[Alert]:
        return [a for a in alerts if a.level == level]


class DashboardView(BaseView):
    def render(self, context):
        pass

    def validate_input(self, data):
        return True

    def render_dashboard(self, patient_id: str):
        print(f"📊 Панель для пациента {patient_id}")

    def show_trends(self, measurements: List[Measurement]):
        print(f"📈 Тренды по {len(measurements)} измерениям")


# ======================
# Infrastructure Layer
# ======================

class AuthService:
    def issue_token(self, user: str) -> AuthInfo:
        return AuthInfo(str(uuid4()), datetime.utcnow(), 3600)

    def validate_token(self, token: str) -> AuthInfo:
        return AuthInfo(token, datetime.utcnow(), 1800)


class NotificationService:
    def push(self, payload: Dict[str, Any]) -> None:
        print(f"[NOTIF PUSH] {payload}")

    def sms(self, payload: Dict[str, Any]) -> None:
        print(f"[NOTIF SMS] {payload}")

    def call(self, payload: Dict[str, Any]) -> None:
        print(f"[NOTIF CALL] to {payload['to']}: {payload['message']}")


class MessageBroker:
    def __init__(self):
        self.subscribers: Dict[str, List[Callable]] = {}

    def publish(self, topic: str, msg: Any) -> None:
        if topic in self.subscribers:
            for cb in self.subscribers[topic]:
                cb(msg)

    def subscribe(self, topic: str, callback: Callable) -> None:
        if topic not in self.subscribers:
            self.subscribers[topic] = []
        self.subscribers[topic].append(callback)


class Database:
    def connect(self) -> bool:
        return True

    def query(self, sql: str) -> Optional[Patient]:
        # Mock
        return Patient("P001", "Тест", datetime(1950, 1, 1), ContactInfo("", "", ""))

    def backup(self) -> bool:
        return True


class StorageAdapter:
    def __init__(self):
        self.store: Dict[str, bytes] = {}

    def save(self, blob: bytes) -> str:
        key = str(uuid4())
        self.store[key] = blob
        return key

    def retrieve(self, obj_id: str) -> Optional[bytes]:
        return self.store.get(obj_id)


class TLSLayer:
    @staticmethod
    def establish_secure_channel(endpoint: str) -> bool:
        print(f"[🔐 TLS] Secure channel to {endpoint} established")
        return True


class BackupService:
    def __init__(self, db: Database, storage: StorageAdapter):
        self.db = db
        self.storage = storage

    def schedule_backup(self) -> str:
        return self.storage.save(b"mock_backup_data")

    def restore(self, point: str) -> bool:
        return bool(self.storage.retrieve(point))


# ======================
# Entry Points & Workers
# ======================

class ApiGateway:
    def __init__(self, auth_controller: AuthController):
        self.auth_ctrl = auth_controller

    def route(self, request: Dict[str, Any]) -> Dict[str, Any]:
        token = request.get("auth_token")
        if not self.auth_ctrl.authenticate(token):
            return {"error": "Unauthorized"}
        return {"status": "routed"}

    def rate_limit(self, client_id: str) -> bool:
        return True  # Mock

    def preprocess(self, req: Dict[str, Any]) -> Dict[str, Any]:
        return req


class HubFirmware:
    def __init__(self, hub: Hub, device_controller: DeviceController):
        self.hub = hub
        self.dev_ctrl = device_controller

    def collect(self) -> None:
        if self.hub.patient:
            for device in self.hub.patient.devices:
                measurement = device.read()
                self.hub.preprocess(measurement)
                payload = {
                    "device_id": device.id,
                    "timestamp": measurement.timestamp.isoformat(),
                    "values": measurement.values
                }
                self.dev_ctrl.receive_measurement(payload)

    def sync(self) -> None:
        measurements = self.hub.sync_to_cloud()
        # Send via TLS to cloud
        TLSLayer.establish_secure_channel("cloud.omis.by")


class WorkerService:
    def __init__(self, db: Database, message_broker: MessageBroker):
        self.db = db
        self.broker = message_broker

    def process_queue(self) -> None:
        # Process alert queue, sync queue, etc.
        pass

    def run_analytics_batch(self) -> None:
        # Run ML inference on recent measurements
        pass


# ======================
# ML & Edge Autonomy
# ======================

class FeatureExtractor:
    @staticmethod
    def extract(measurements: List[Measurement]) -> Dict[str, float]:
        return {"mean_hr": sum(m.values.get("hr", 0) for m in measurements) / len(measurements)}


class RiskModel:
    def predict(self, features: Dict[str, float]) -> float:
        return 0.75  # Mock risk score


class ModelRegistry:
    def __init__(self):
        self.models: Dict[str, RiskModel] = {"default": RiskModel()}

    def get_latest(self) -> RiskModel:
        return self.models["default"]

    def register(self, name: str, model: RiskModel) -> None:
        self.models[name] = model


class DataLake:
    def __init__(self):
        self.data: List[Measurement] = []

    def store(self, raw: Measurement) -> None:
        self.data.append(raw)

    def query(self, patient_id: str) -> List[Measurement]:
        return self.data  # Simplified


class EdgeAnalyzer:
    def __init__(self, risk_model: RiskModel):
        self.model = risk_model

    def ingest(self, buffered_data: List[Measurement]) -> None:
        features = FeatureExtractor.extract(buffered_data)
        score = self.model.predict(features)
        if score > 0.7:
            # Trigger local alert without cloud
            pass

    def run_anomaly_detection(self) -> bool:
        return False  # Placeholder

    def generate_local_alert(self) -> Alert:
        patient = Patient("EDGE", "Edge User", datetime(1950, 1, 1), ContactInfo("", "", ""))
        return Alert(patient, AlertLevel.WARNING, "Anomaly detected locally")


class SyncManager:
    def sync_when_online(self, data: List[Measurement]) -> bool:
        return True


class LocalStorage:
    def __init__(self):
        self.data = []

    def write(self, data: Any) -> None:
        self.data.append(data)

    def read(self, time_range: tuple) -> List[Any]:
        return self.data


class EnergyManager:
    def monitor_battery(self) -> float:
        return 0.85

    def schedule_sleep(self, duration_sec: int) -> None:
        pass


# ======================
# Smart Home Integration
# ======================

class HomeDevice:
    def __init__(self, device_id: str, device_type: str):
        self.device_id = device_id  # Исправлена опечатка: deviceld → device_id
        self.device_type = device_type  # Исправлена опечатка: deviceType → device_type
        self.state = "off"


class SmartHomeController:
    def __init__(self):
        self.devices: Dict[str, HomeDevice] = {}

    def register_device(self, info: Dict[str, str]) -> None:
        dev = HomeDevice(info["id"], info["type"])
        self.devices[info["id"]] = dev

    def get_device_state(self, dev_id: str) -> str:
        return self.devices.get(dev_id, HomeDevice("unknown", "none")).state

    def control_device(self, dev_id: str, action: str) -> bool:
        if dev_id in self.devices:
            self.devices[dev_id].state = action
            return True
        return False


class SafetyPolicy:
    def __init__(self, controller: SmartHomeController):
        self.controller = controller

    def evaluate(self, context: Dict[str, Any]) -> bool:
        # e.g., if stove is on and no motion for 30 min → cut off
        return True

    def trigger_action(self, action: str) -> None:
        self.controller.control_device("stove_01", "off")


# ======================
# User & System Entry
# ======================

class User:
    def __init__(self, user_id: str, name: str, role: str, auth: AuthInfo):
        self.id = user_id
        self.name = name
        self.role = role  # "relative", "doctor", "patient"
        self.auth = auth


# ======================
# Инициализация и демонстрация связей
# ======================

if __name__ == "__main__":
    # Инфраструктурные сервисы
    db = Database()
    storage = StorageAdapter()
    auth_service = AuthService()
    notif_service = NotificationService()
    broker = MessageBroker()
    backup_service = BackupService(db, storage)

    # Контроллеры
    auth_ctrl = AuthController(auth_service)
    notif_ctrl = NotificationController(notif_service)
    hub_ctrl = HubController(db)
    patient_ctrl = PatientController(db)
    device_ctrl = DeviceController(broker, hub_ctrl)
    alert_ctrl = AlertController(notif_ctrl)

    # Пациент и его данные
    contact = ContactInfo(
        phone="+375291234567",
        email="maria@example.com",
        emergency_contact="+375297654321"
    )
    patient = Patient(
        patient_id="P100",
        name="Мария Петровна",
        birth_date=datetime(1947, 3, 12),
        contact=contact
    )

    # Хаб и привязка к пациенту
    hub = Hub(hub_id="H100", ip="192.168.1.100")
    hub.patient = patient
    hub_ctrl.hubs[hub.id] = hub  # Регистрация хаба в контроллере

    # Устройства пациента
    wearable = Device("D101", DeviceType.WEARABLE, "2.1")
    fall_sensor = Device("D102", DeviceType.FALL_SENSOR, "1.8")
    patient.add_device(wearable)
    patient.add_device(fall_sensor)
    hub.add_device(wearable)
    hub.add_device(fall_sensor)

    # Назначение и напоминание
    prescription = Prescription(medication="Аспирин 100мг", schedule="09:00")
    patient.add_prescription(prescription)
    reminder = Reminder(
        patient=patient,
        prescription=prescription,
        due_time=datetime.utcnow() + timedelta(minutes=2)
    )

    # Отображение и взаимодействие
    mobile_view = MobileAppView()
    reminder.send(mobile_view)  # Отправка push-уведомления
    patient.acknowledge_reminder(reminder)  # Подтверждение пациентом

    # Сбор данных через хаб
    hub_firmware = HubFirmware(hub, device_ctrl)
    hub_firmware.collect()  # Имитация чтения с устройств и буферизации
    hub_firmware.sync()     # Синхронизация с облаком через TLS

    # Генерация критического оповещения
    alert_payload = {
        "patient_id": patient.id,
        "level": AlertLevel.CRITICAL.value,
        "reason": "Обнаружено падение без движения 30 сек"
    }
    alert = alert_ctrl.create_alert(alert_payload)

    # Отображение состояния
    profile_view = PatientProfileView()
    profile_view.render_profile(patient)
    profile_view.show_medications(patient.prescriptions)

    alert_list_view = AlertListView()
    alert_list_view.render_alerts([alert])