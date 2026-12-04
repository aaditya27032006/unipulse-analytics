import math

def analyze_attendance(total_classes: int, attended_classes: int, target_pct: float = 75.0) -> dict:
    if total_classes == 0:
        return {"percentage": 0.0, "status": "No Classes", "classes_needed": 0, "can_miss": 0}

    current_pct = round((attended_classes / total_classes) * 100, 2)

    if current_pct < target_pct:
        needed = math.ceil((target_pct * total_classes - 100 * attended_classes) / (100 - target_pct))
        return {
            "percentage": current_pct,
            "status": "Shortage Alert",
            "classes_needed": max(0, needed),
            "can_miss": 0
        }
    else:
        can_miss = math.floor((100 * attended_classes - target_pct * total_classes) / target_pct)
        return {
            "percentage": current_pct,
            "status": "Safe",
            "classes_needed": 0,
            "can_miss": max(0, can_miss)
        }

def calculate_placement_readiness(cgpa: float, aptitude: float, coding_solved: int, certs: int, attendance_pct: float) -> dict:
    cgpa_points = min(cgpa * 4.0, 40.0)              # Max 40 points
    aptitude_points = min(aptitude * 0.25, 25.0)     # Max 25 points
    coding_points = min(coding_solved * 0.1, 20.0)   # Max 20 points
    cert_points = min(certs * 5.0, 15.0)             # Max 15 points

    score = round(cgpa_points + aptitude_points + coding_points + cert_points, 2)

    if attendance_pct < 75.0 or cgpa < 6.0:
        risk = "High Risk"
    elif score < 55.0 or attendance_pct < 80.0:
        risk = "Moderate Risk"
    else:
        risk = "Placement Ready"

    return {"readiness_score": score, "risk_status": risk}