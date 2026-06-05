"""
Drone Filo Yönetim Sistemi — Flask Web Sunucusu
C++ kodundaki tüm sınıf yapısı ve iş mantığı birebir Python'a taşınmıştır.
"""

import os
import math
import enum
import threading
from abc import ABC, abstractmethod
from datetime import datetime
from flask import Flask, render_template, jsonify, request

app = Flask(__name__)

# ==========================================
# DRONE DURUM ENUM
# ==========================================
class DroneStatus(enum.Enum):
    Idle = 0        # Boşta
    OnMission = 1   # Görevde
    LowBattery = 2  # Yetersiz Batarya

def status_to_string(status):
    mapping = {
        DroneStatus.Idle: "Bosta",
        DroneStatus.OnMission: "Gorevde",
        DroneStatus.LowBattery: "Yetersiz Batarya"
    }
    return mapping.get(status, "Bilinmiyor")

# ==========================================
# HATA KONTROLÜ (EXCEPTION HANDLING)
# ==========================================
class DroneException(Exception):
    pass

class BatteryLowException(DroneException):
    pass

class InvalidDroneIdException(DroneException):
    pass

class FileException(DroneException):
    pass

class InvalidInputException(DroneException):
    pass

# ==========================================
# SİSTEM LOGLAMA YAPISI (LOGGER SINGLETON)
# ==========================================
class Logger:
    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        with cls._lock:
            if cls._instance is None:
                cls._instance = super().__new__(cls)
                cls._instance._initialized = False
            return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        self._log_entries = []  # Bellekte log tutma (frontend için)
        self._max_entries = 500
        try:
            self._log_file = open("system.log", "a", encoding="utf-8")
        except Exception:
            self._log_file = None

    def _get_timestamp(self):
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    def log(self, level, message):
        ts = self._get_timestamp()
        entry = {"timestamp": ts, "level": level, "message": message}
        self._log_entries.append(entry)
        if len(self._log_entries) > self._max_entries:
            self._log_entries = self._log_entries[-self._max_entries:]

        formatted = f"[{ts}] [{level}] {message}"
        print(formatted)

        if self._log_file:
            try:
                self._log_file.write(formatted + "\n")
                self._log_file.flush()
            except Exception:
                pass

    def info(self, message):
        self.log("INFO", message)

    def warn(self, message):
        self.log("WARNING", message)

    def error(self, message):
        self.log("ERROR", message)

    def get_logs(self, count=100):
        return self._log_entries[-count:]

    @classmethod
    def get_instance(cls):
        return cls()

# ==========================================
# INTERFACE (TASK EXECUTOR) + BASE CLASS (DRONE)
# ==========================================
class Drone(ABC):
    def __init__(self, drone_id, model):
        self.id = drone_id
        self.model = model
        self.speed = 0.0        # m/s cinsinden anlık hız
        self.altitude = 0.0     # metre cinsinden anlık irtifa
        self.x = 0.0            # 2D koordinat
        self.y = 0.0            # 2D koordinat
        self.battery = 100.0    # 0-100 arası batarya seviyesi
        self.status = DroneStatus.Idle
        self.current_task = "Yok"
        # Görev hedef parametreleri
        self.target_x = 0.0
        self.target_y = 0.0
        self.target_speed = 0.0
        self.target_altitude = 0.0

    @abstractmethod
    def u_cus_yap(self, tx, ty, s, alt):
        pass

    @abstractmethod
    def get_drone_type(self):
        pass

    def execute_task(self, task_name):
        """C++ executeTask birebir karşılığı"""
        if self.battery < 20.0:
            self.status = DroneStatus.LowBattery
            raise BatteryLowException(
                f"Drone ID {self.id} yetersiz batarya seviyesine sahip "
                f"({int(self.battery)}%). Gorev atanamaz!"
            )
        self.current_task = task_name
        self.status = DroneStatus.OnMission
        Logger.get_instance().info(
            f"Drone ID {self.id} '{task_name}' gorevine basladi."
        )

    def charge(self):
        """C++ charge() birebir karşılığı"""
        self.battery = 100.0
        if self.status == DroneStatus.LowBattery:
            self.status = DroneStatus.Idle
        Logger.get_instance().info(
            f"Drone ID {self.id} bataryasi tamamen sarj edildi (%100)."
        )

    def update_battery(self, drain_amount):
        """C++ updateBattery birebir karşılığı"""
        self.battery -= drain_amount
        if self.battery < 0.0:
            self.battery = 0.0
        if self.battery < 20.0 and self.status != DroneStatus.LowBattery:
            self.status = DroneStatus.LowBattery
            Logger.get_instance().warn(
                f"Drone ID {self.id} bataryasi kritik seviyenin altina dustu! (%20 altinda)"
            )

    def set_targets(self, tx, ty, ts, ta):
        self.target_x = tx
        self.target_y = ty
        self.target_speed = ts
        self.target_altitude = ta

    def set_battery(self, bat):
        self.battery = max(0.0, min(100.0, bat))
        if self.battery < 20.0:
            self.status = DroneStatus.LowBattery

    def to_dict(self):
        """JSON serializasyonu için"""
        return {
            "id": self.id,
            "model": self.model,
            "type": self.get_drone_type(),
            "speed": round(self.speed, 2),
            "altitude": round(self.altitude, 2),
            "x": round(self.x, 2),
            "y": round(self.y, 2),
            "battery": round(self.battery, 1),
            "status": status_to_string(self.status),
            "statusEnum": self.status.value,
            "currentTask": self.current_task,
            "targetX": round(self.target_x, 2),
            "targetY": round(self.target_y, 2),
            "targetSpeed": round(self.target_speed, 2),
            "targetAltitude": round(self.target_altitude, 2),
        }


# ==========================================
# KEŞİF DRONU (RECONNAISSANCE DRONE)
# ==========================================
class ReconnaissanceDrone(Drone):
    def __init__(self, drone_id, model, camera_resolution, has_night_vision):
        super().__init__(drone_id, model)
        self.camera_resolution = camera_resolution
        self.has_night_vision = has_night_vision

    def u_cus_yap(self, tx, ty, s, alt):
        """C++ ReconnaissanceDrone::uCusYap birebir karşılığı"""
        self.set_targets(tx, ty, s, alt)

        dx = tx - self.x
        dy = ty - self.y
        distance = math.sqrt(dx * dx + dy * dy)

        if distance < 0.1:
            # Hedefe ulaşıldı
            self.speed = 0.0
            self.altitude = 0.0
            self.status = DroneStatus.Idle
            self.current_task = "Yok"
            Logger.get_instance().info(
                f"Kesif Dronu (ID: {self.id}) gorev koordinatina ulasti ve gorevi tamamladi."
            )
            return

        # Adım büyüklüğü (Simülasyon hızı)
        step = s / 5.0
        if step > distance:
            step = distance

        ratio = step / distance
        self.x += dx * ratio
        self.y += dy * ratio
        self.speed = s
        self.altitude = alt

        # Keşif dronu batarya tüketim formülü (C++ ile birebir)
        base_drain = 3.0 + (alt * 0.05) + (s * 0.1)
        if self.has_night_vision:
            base_drain += 1.5  # Gece görüş sensörleri enerji tüketir

        self.update_battery(base_drain)

        Logger.get_instance().info(
            f"Kesif Dronu (ID: {self.id}) hedefe ucuyor. "
            f"Koordinat: ({self.x:.2f}, {self.y:.2f}) | "
            f"Hiz: {self.speed:.1f} m/s | Irtifa: {self.altitude:.1f}m | "
            f"Batarya: %{int(self.battery)}"
        )

    def get_drone_type(self):
        return "RECON"

    def to_dict(self):
        d = super().to_dict()
        d["cameraResolution"] = self.camera_resolution
        d["hasNightVision"] = self.has_night_vision
        return d


# ==========================================
# KARGO DRONU (CARGO DRONE)
# ==========================================
class CargoDrone(Drone):
    def __init__(self, drone_id, model, cargo_capacity, current_cargo_weight=0.0):
        super().__init__(drone_id, model)
        self.cargo_capacity = cargo_capacity
        self.current_cargo_weight = current_cargo_weight

    def load_cargo(self, weight):
        """C++ loadCargo birebir karşılığı"""
        if weight < 0.0:
            raise InvalidInputException("Yuk miktari negatif olamaz!")
        if self.current_cargo_weight + weight > self.cargo_capacity:
            raise InvalidInputException(
                f"Kargo kapasitesi asildi! Kapasite: {self.cargo_capacity} kg, "
                f"Yuklenmek istenen: {self.current_cargo_weight + weight} kg"
            )
        self.current_cargo_weight += weight
        Logger.get_instance().info(
            f"Kargo Dronu (ID: {self.id}) drona {weight} kg yuk yuklendi."
        )

    def unload_cargo(self):
        """C++ unloadCargo birebir karşılığı"""
        if self.current_cargo_weight > 0.0:
            Logger.get_instance().info(
                f"Kargo Dronu (ID: {self.id}) {self.current_cargo_weight} kg yuk bosaltildi."
            )
            self.current_cargo_weight = 0.0

    def u_cus_yap(self, tx, ty, s, alt):
        """C++ CargoDrone::uCusYap birebir karşılığı"""
        self.set_targets(tx, ty, s, alt)

        dx = tx - self.x
        dy = ty - self.y
        distance = math.sqrt(dx * dx + dy * dy)

        if distance < 0.1:
            self.speed = 0.0
            self.altitude = 0.0
            self.status = DroneStatus.Idle
            self.current_task = "Yok"
            Logger.get_instance().info(
                f"Kargo Dronu (ID: {self.id}) teslimat noktasina ulasti ve gorevi tamamladi."
            )
            self.unload_cargo()  # Yük otomatik teslim edilir
            return

        step = s / 5.0
        if step > distance:
            step = distance

        ratio = step / distance
        self.x += dx * ratio
        self.y += dy * ratio
        self.speed = s
        self.altitude = alt

        # Kargo dronu batarya tüketim formülü (C++ ile birebir)
        weight_factor = 1.0 + (self.current_cargo_weight / self.cargo_capacity) if self.cargo_capacity > 0 else 1.0
        base_drain = (5.0 + (alt * 0.08) + (s * 0.15)) * weight_factor

        self.update_battery(base_drain)

        Logger.get_instance().info(
            f"Kargo Dronu (ID: {self.id}) hedefe ucuyor. "
            f"Koordinat: ({self.x:.2f}, {self.y:.2f}) | "
            f"Yuk: {self.current_cargo_weight:.1f} kg | "
            f"Hiz: {self.speed:.1f} m/s | Irtifa: {self.altitude:.1f}m | "
            f"Batarya: %{int(self.battery)}"
        )

    def get_drone_type(self):
        return "CARGO"

    def to_dict(self):
        d = super().to_dict()
        d["cargoCapacity"] = self.cargo_capacity
        d["currentCargoWeight"] = self.current_cargo_weight
        return d


# ==========================================
# FİLO YÖNETİCİSİ (FLEET MANAGER)
# ==========================================
class FleetManager:
    def __init__(self):
        self.drones = []

    def add_drone(self, drone):
        """C++ addDrone birebir karşılığı"""
        if drone is None:
            return
        for d in self.drones:
            if d.id == drone.id:
                raise InvalidInputException(
                    f"Hata: {drone.id} ID'li drone zaten kayitli!"
                )
        self.drones.append(drone)
        Logger.get_instance().info(
            f"Yeni Drone eklendi. ID: {drone.id}, Model: {drone.model}, Tip: {drone.get_drone_type()}"
        )

    def find_drone(self, drone_id):
        """C++ findDrone birebir karşılığı"""
        for drone in self.drones:
            if drone.id == drone_id:
                return drone
        raise InvalidDroneIdException(
            f"Hata: ID'si {drone_id} olan drone filoda bulunamadi!"
        )

    def assign_task(self, drone_id, task_name, tx, ty, ts, ta):
        """C++ assignTask birebir karşılığı"""
        drone = self.find_drone(drone_id)
        drone.execute_task(task_name)
        drone.set_targets(tx, ty, ts, ta)

    def simulate_step(self):
        """C++ simulateStep birebir karşılığı"""
        active_mission = False
        Logger.get_instance().info("Simulasyon adimi baslatiliyor, zaman ilerletiliyor...")

        for drone in self.drones:
            if drone.status == DroneStatus.OnMission:
                active_mission = True

                # Batarya 0 kontrolü
                if drone.battery <= 0.0:
                    Logger.get_instance().error(
                        f"Drone ID {drone.id} bataryasi tamamen tukendi! "
                        f"Acil inis yapmak zorunda kaldi."
                    )
                    drone.status = DroneStatus.LowBattery
                    drone.speed = 0.0
                    drone.altitude = 0.0
                    drone.current_task = "Kaza/Zorunlu Inis"
                    continue

                # Uçuş simülasyonu (Polimorfik fonksiyon çağrısı)
                drone.u_cus_yap(
                    drone.target_x, drone.target_y,
                    drone.target_speed, drone.target_altitude
                )

        if not active_mission:
            Logger.get_instance().warn(
                "Gorevde olan hicbir drone bulunmuyor. "
                "Zaman ilerletildi ancak konumlar degismedi."
            )

    def charge_all(self):
        """C++ chargeAll birebir karşılığı"""
        if not self.drones:
            return
        for drone in self.drones:
            drone.charge()

    def save_report(self, filename):
        """C++ saveReport birebir karşılığı"""
        try:
            with open(filename, "w", encoding="utf-8") as f:
                f.write("=======================================================\n")
                f.write("              DRONE FILO YONETIM RAPORU                \n")
                f.write("=======================================================\n")
                f.write(f"Toplam Drone Sayisi: {len(self.drones)}\n\n")

                active_count = 0
                idle_count = 0
                low_bat_count = 0

                for drone in self.drones:
                    f.write(f"ID: {drone.id} | Model: {drone.model} | Tip: {drone.get_drone_type()}\n")
                    f.write(f"  Son Durum   : {status_to_string(drone.status)}\n")
                    f.write(f"  Son Konum   : ({drone.x}, {drone.y})\n")
                    f.write(f"  Batarya     : %{int(drone.battery)}\n")
                    f.write(f"  Aktif Gorev : {drone.current_task}\n")
                    f.write("-------------------------------------------------------\n")

                    if drone.status == DroneStatus.OnMission:
                        active_count += 1
                    elif drone.status == DroneStatus.Idle:
                        idle_count += 1
                    elif drone.status == DroneStatus.LowBattery:
                        low_bat_count += 1

                f.write("\nOzet Istatistikler:\n")
                f.write(f"  Gorevde Olanlar   : {active_count}\n")
                f.write(f"  Bosta Olanlar     : {idle_count}\n")
                f.write(f"  Dusuk Bataryalilar: {low_bat_count}\n")
                f.write("=======================================================\n")

            Logger.get_instance().info(f"Genel rapor basariyla kaydedildi: {filename}")
        except Exception as e:
            raise FileException(f"Rapor dosyası ({filename}) kayit amaciyla acilamadi! {e}")

    def save_fleet_state(self, filename):
        """C++ saveFleetState birebir karşılığı — aynı CSV formatı"""
        try:
            with open(filename, "w", encoding="utf-8") as f:
                for drone in self.drones:
                    if drone.get_drone_type() == "RECON":
                        f.write(
                            f"RECON,{drone.id},{drone.model},{drone.battery},"
                            f"{drone.x},{drone.y},{drone.speed},{drone.altitude},"
                            f"{drone.status.value},{drone.current_task},"
                            f"{drone.target_x},{drone.target_y},"
                            f"{drone.target_speed},{drone.target_altitude},"
                            f"{drone.camera_resolution},"
                            f"{'1' if drone.has_night_vision else '0'}\n"
                        )
                    elif drone.get_drone_type() == "CARGO":
                        f.write(
                            f"CARGO,{drone.id},{drone.model},{drone.battery},"
                            f"{drone.x},{drone.y},{drone.speed},{drone.altitude},"
                            f"{drone.status.value},{drone.current_task},"
                            f"{drone.target_x},{drone.target_y},"
                            f"{drone.target_speed},{drone.target_altitude},"
                            f"{drone.cargo_capacity},{drone.current_cargo_weight}\n"
                        )
            Logger.get_instance().info(f"Filo durumu basariyla kaydedildi: {filename}")
        except Exception as e:
            raise FileException(f"Durum kayit dosyası ({filename}) acilamadi! {e}")

    def load_fleet_state(self, filename):
        """C++ loadFleetState birebir karşılığı — aynı CSV formatı"""
        if not os.path.exists(filename):
            Logger.get_instance().warn(
                f"Eski filo veri dosyası bulunamadi ({filename}). Temiz filo ile baslatiliyor."
            )
            return

        loaded_count = 0
        try:
            with open(filename, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    parts = line.split(",")
                    try:
                        dtype = parts[0]
                        if dtype == "RECON" and len(parts) >= 16:
                            did = int(parts[1])
                            model = parts[2]
                            bat = float(parts[3])
                            px, py = float(parts[4]), float(parts[5])
                            spd, alt_val = float(parts[6]), float(parts[7])
                            stat_int = int(parts[8])
                            task = parts[9]
                            ttx, tty = float(parts[10]), float(parts[11])
                            tts, tta = float(parts[12]), float(parts[13])
                            res = parts[14]
                            nv = parts[15] == "1"

                            rd = ReconnaissanceDrone(did, model, res, nv)
                            rd.set_battery(bat)
                            rd.x, rd.y = px, py
                            rd.speed, rd.altitude = spd, alt_val
                            rd.status = DroneStatus(stat_int)
                            rd.current_task = task
                            rd.set_targets(ttx, tty, tts, tta)
                            self.drones.append(rd)
                            loaded_count += 1

                        elif dtype == "CARGO" and len(parts) >= 16:
                            did = int(parts[1])
                            model = parts[2]
                            bat = float(parts[3])
                            px, py = float(parts[4]), float(parts[5])
                            spd, alt_val = float(parts[6]), float(parts[7])
                            stat_int = int(parts[8])
                            task = parts[9]
                            ttx, tty = float(parts[10]), float(parts[11])
                            tts, tta = float(parts[12]), float(parts[13])
                            cap = float(parts[14])
                            weight = float(parts[15])

                            cd = CargoDrone(did, model, cap, weight)
                            cd.set_battery(bat)
                            cd.x, cd.y = px, py
                            cd.speed, cd.altitude = spd, alt_val
                            cd.status = DroneStatus(stat_int)
                            cd.current_task = task
                            cd.set_targets(ttx, tty, tts, tta)
                            self.drones.append(cd)
                            loaded_count += 1

                    except Exception as e:
                        Logger.get_instance().error(
                            f"Satir okunurken hata olustu. Satir atlaniyor. Hata: {e}"
                        )
        except Exception as e:
            Logger.get_instance().error(f"Dosya okuma hatasi: {e}")

        Logger.get_instance().info(
            f"Eski filo basariyla yuklendi. Toplam yuklenen: {loaded_count} drone."
        )

    def get_fleet_dict(self):
        return [drone.to_dict() for drone in self.drones]


# ==========================================
# FLASK UYGULAMASI — GLOBAL FLEET MANAGER
# ==========================================
logger = Logger.get_instance()
logger.info("Drone Filo Yonetim Sistemi baslatiliyor...")

fleet = FleetManager()

# Program açılırken eski filo durumunu oku
try:
    fleet.load_fleet_state("filo_durumu.txt")
except Exception as e:
    logger.error(f"Eski veri yuklenirken beklenmedik hata: {e}")


# ==========================================
# FLASK ROUTES
# ==========================================
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/fleet", methods=["GET"])
def get_fleet():
    """Tüm drone'ların durumunu JSON olarak döndür"""
    return jsonify({
        "drones": fleet.get_fleet_dict(),
        "total": len(fleet.drones)
    })


@app.route("/api/drone/add", methods=["POST"])
def add_drone():
    """Yeni drone ekle"""
    data = request.json
    try:
        drone_type = data.get("type", "").upper()
        drone_id = int(data.get("id", 0))
        model = data.get("model", "")

        if not model:
            return jsonify({"error": "Model adi bos olamaz!"}), 400

        if drone_type == "RECON":
            resolution = data.get("cameraResolution", "1080p")
            night_vision = bool(data.get("hasNightVision", False))
            drone = ReconnaissanceDrone(drone_id, model, resolution, night_vision)
        elif drone_type == "CARGO":
            capacity = float(data.get("cargoCapacity", 10.0))
            weight = float(data.get("currentCargoWeight", 0.0))
            drone = CargoDrone(drone_id, model, capacity, weight)
        else:
            return jsonify({"error": "Gecersiz drone tipi! RECON veya CARGO olmali."}), 400

        fleet.add_drone(drone)
        return jsonify({"success": True, "message": f"Drone ID {drone_id} basariyla eklendi."})

    except InvalidInputException as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        return jsonify({"error": f"Drone eklenirken hata: {e}"}), 500


@app.route("/api/drone/<int:drone_id>/task", methods=["POST"])
def assign_task(drone_id):
    """Drone'a görev ata"""
    data = request.json
    try:
        task_name = data.get("taskName", "")
        tx = float(data.get("targetX", 0))
        ty = float(data.get("targetY", 0))
        ts = float(data.get("targetSpeed", 10))
        ta = float(data.get("targetAltitude", 50))

        if not task_name:
            return jsonify({"error": "Gorev adi bos olamaz!"}), 400

        # Kargo dronu ise yük yükleme
        try:
            drone = fleet.find_drone(drone_id)
            if drone.get_drone_type() == "CARGO" and data.get("loadCargo"):
                cargo_weight = float(data.get("cargoWeight", 0))
                if cargo_weight > 0:
                    drone.load_cargo(cargo_weight)
        except Exception:
            pass

        fleet.assign_task(drone_id, task_name, tx, ty, ts, ta)
        return jsonify({"success": True, "message": f"Drone ID {drone_id} goreve atandi."})

    except BatteryLowException as e:
        return jsonify({"error": str(e)}), 400
    except InvalidDroneIdException as e:
        return jsonify({"error": str(e)}), 404
    except Exception as e:
        return jsonify({"error": f"Gorev atanamadi: {e}"}), 500


@app.route("/api/simulate", methods=["POST"])
def simulate():
    """Simülasyon adımı ilerlet"""
    data = request.json or {}
    steps = int(data.get("steps", 1))
    steps = max(1, min(steps, 50))

    for i in range(steps):
        fleet.simulate_step()

    return jsonify({
        "success": True,
        "message": f"{steps} simulasyon adimi tamamlandi.",
        "drones": fleet.get_fleet_dict()
    })


@app.route("/api/charge-all", methods=["POST"])
def charge_all():
    """Tüm drone'ları şarj et"""
    if not fleet.drones:
        return jsonify({"error": "Sarj edilecek drone yok."}), 400
    fleet.charge_all()
    return jsonify({"success": True, "message": "Tum dronlar sarj edildi."})


@app.route("/api/save", methods=["POST"])
def save_state():
    """Rapor ve filo durumunu kaydet"""
    try:
        fleet.save_report("rapor.txt")
        fleet.save_fleet_state("filo_durumu.txt")
        return jsonify({"success": True, "message": "Rapor ve filo durumu kaydedildi."})
    except FileException as e:
        return jsonify({"error": str(e)}), 500
    except Exception as e:
        return jsonify({"error": f"Kaydetme hatasi: {e}"}), 500


@app.route("/api/logs", methods=["GET"])
def get_logs():
    """Son log mesajlarını getir"""
    count = request.args.get("count", 100, type=int)
    return jsonify({"logs": logger.get_logs(count)})


# ==========================================
# SUNUCU BAŞLATMA
# ==========================================
if __name__ == "__main__":
    print("\n" + "=" * 55)
    print("  DRONE FILO YONETIM SISTEMI — WEB SUNUCUSU")
    print("  http://localhost:5000 adresinden erisebilirsiniz")
    print("=" * 55 + "\n")
    app.run(debug=True, host="0.0.0.0", port=5000)
