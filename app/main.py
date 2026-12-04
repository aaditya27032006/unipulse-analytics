import io
import traceback
import pandas as pd
from fastapi import FastAPI, Depends, UploadFile, File, Request, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from app.database import engine, Base, get_db
from app import models
from app.risk_engine import analyze_attendance, calculate_placement_readiness

Base.metadata.create_all(bind=engine)

app = FastAPI(title="UniPulse Academic & Placement Analytics")
templates = Jinja2Templates(directory="templates")

@app.get("/", response_class=HTMLResponse)
def dashboard(request: Request, msg: str = "", err: str = ""):
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={"msg": msg, "err": err}
    )

@app.post("/upload-file/")
async def upload_students_file(file: UploadFile = File(...), db: Session = Depends(get_db)):
    try:
        filename = file.filename.lower()
        if not (filename.endswith(".csv") or filename.endswith(".xlsx")):
            return RedirectResponse(url="/?err=Sirf+.csv+ya+.xlsx+file+upload+karein", status_code=303)

        contents = await file.read()
        if filename.endswith(".csv"):
            df = pd.read_csv(io.BytesIO(contents))
        else:
            df = pd.read_excel(io.BytesIO(contents))

        df.columns = df.columns.str.strip().str.lower()
        required_cols = {"roll_no", "full_name", "department", "semester", "current_cgpa",
                         "total_classes", "attended_classes", "aptitude_score",
                         "coding_problems_solved", "certifications_count"}

        if not required_cols.issubset(set(df.columns)):
            missing = ", ".join(required_cols - set(df.columns))
            return RedirectResponse(url=f"/?err=Missing+columns:+{missing}", status_code=303)

        df.fillna({
            "current_cgpa": 0.0,
            "total_classes": 0,
            "attended_classes": 0,
            "aptitude_score": 0.0,
            "coding_problems_solved": 0,
            "certifications_count": 0
        }, inplace=True)

        added_count = 0
        for _, row in df.iterrows():
            roll = str(row["roll_no"]).strip()
            student = db.query(models.Student).filter(models.Student.roll_no == roll).first()

            if not student:
                student = models.Student(
                    roll_no=roll,
                    full_name=str(row["full_name"]).strip(),
                    department=str(row["department"]).strip(),
                    semester=int(row["semester"]),
                    current_cgpa=float(row["current_cgpa"])
                )
                db.add(student)
                db.commit()
                db.refresh(student)
                added_count += 1
            else:
                student.current_cgpa = float(row["current_cgpa"])
                db.commit()

            att = db.query(models.Attendance).filter(models.Attendance.student_id == student.student_id).first()
            if not att:
                att = models.Attendance(
                    student_id=student.student_id,
                    course_code="CSCA-ALL",
                    total_classes=int(row["total_classes"]),
                    attended_classes=int(row["attended_classes"])
                )
                db.add(att)
            else:
                att.total_classes = int(row["total_classes"])
                att.attended_classes = int(row["attended_classes"])

            att_stats = analyze_attendance(int(row["total_classes"]), int(row["attended_classes"]))
            att_pct = att_stats.get("percentage", att_stats.get("attendance_percentage", 0))

            place_stats = calculate_placement_readiness(
                float(row["current_cgpa"]),
                float(row["aptitude_score"]),
                int(row["coding_problems_solved"]),
                int(row["certifications_count"]),
                att_pct
            )
            r_score = place_stats.get("readiness_score", place_stats.get("score", 0))
            r_status = place_stats.get("risk_status", place_stats.get("status", "Evaluated"))

            profile = db.query(models.PlacementProfile).filter(models.PlacementProfile.student_id == student.student_id).first()
            if not profile:
                profile = models.PlacementProfile(
                    student_id=student.student_id,
                    aptitude_score=float(row["aptitude_score"]),
                    coding_problems_solved=int(row["coding_problems_solved"]),
                    certifications_count=int(row["certifications_count"]),
                    readiness_score=r_score,
                    risk_status=r_status
                )
                db.add(profile)
            else:
                profile.aptitude_score = float(row["aptitude_score"])
                profile.coding_problems_solved = int(row["coding_problems_solved"])
                profile.certifications_count = int(row["certifications_count"])
                profile.readiness_score = r_score
                profile.risk_status = r_status

            db.commit()

        return RedirectResponse(url=f"/?msg=Success!+{added_count}+new+students+processed.", status_code=303)

    except Exception as e:
        traceback.print_exc()
        err_text = f"{type(e).__name__}: {str(e)}".replace(" ", "+")
        return RedirectResponse(url=f"/?err={err_text}", status_code=303)

@app.get("/api/dashboard-data/")
def get_dashboard_data(db: Session = Depends(get_db)):
    students = db.query(models.Student).all()
    results = []

    for s in students:
        att = db.query(models.Attendance).filter(models.Attendance.student_id == s.student_id).first()
        prof = db.query(models.PlacementProfile).filter(models.PlacementProfile.student_id == s.student_id).first()
        att_info = analyze_attendance(att.total_classes, att.attended_classes) if att else {}

        results.append({
            "roll_no": s.roll_no,
            "full_name": s.full_name,
            "department": s.department,
            "semester": s.semester,
            "cgpa": s.current_cgpa,
            "attendance_pct": att_info.get("percentage", att_info.get("attendance_percentage", 0)),
            "attendance_status": att_info.get("status", "N/A"),
            "classes_needed": att_info.get("classes_needed", att_info.get("additional_classes_needed", 0)),
            "readiness_score": prof.readiness_score if prof else 0,
            "risk_status": prof.risk_status if prof else "N/A"
        })

    return {"students": results}

@app.get("/api/report/{roll_no}")
def download_student_report(roll_no: str, db: Session = Depends(get_db)):
    student = db.query(models.Student).filter(models.Student.roll_no == roll_no).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    att = db.query(models.Attendance).filter(models.Attendance.student_id == student.student_id).first()
    prof = db.query(models.PlacementProfile).filter(models.PlacementProfile.student_id == student.student_id).first()
    att_info = analyze_attendance(att.total_classes, att.attended_classes) if att else {}
    att_pct = att_info.get("percentage", att_info.get("attendance_percentage", 0))
    classes_needed = att_info.get("classes_needed", att_info.get("additional_classes_needed", 0))

    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4

    pdf.setFillColorRGB(0.31, 0.27, 0.90)
    pdf.rect(0, height - 90, width, 90, fill=1, stroke=0)
    pdf.setFillColorRGB(1, 1, 1)
    pdf.setFont("Helvetica-Bold", 20)
    pdf.drawString(45, height - 45, "UniPulse Analytics — Student Progress Report")
    pdf.setFont("Helvetica", 11)
    pdf.drawString(45, height - 68, "Smart Academic & Placement Readiness Scorecard")

    pdf.setFillColorRGB(0.1, 0.1, 0.1)
    y = height - 135
    pdf.setFont("Helvetica-Bold", 13)
    pdf.drawString(45, y, "1. Student Profile")
    pdf.line(45, y - 5, width - 45, y - 5)

    pdf.setFont("Helvetica", 11)
    details = [
        f"Full Name: {student.full_name}",
        f"Roll Number: {student.roll_no}",
        f"Department & Semester: {student.department} — Semester {student.semester}",
        f"Current CGPA: {student.current_cgpa} / 10.0"
    ]
    for line in details:
        y -= 24
        pdf.drawString(55, y, line)

    y -= 42
    pdf.setFont("Helvetica-Bold", 13)
    pdf.drawString(45, y, "2. Attendance Shortage Analysis")
    pdf.line(45, y - 5, width - 45, y - 5)

    pdf.setFont("Helvetica", 11)
    action = f"Attend next {classes_needed} consecutive classes to reach 75%." if classes_needed > 0 else "Safe — Attendance is above the 75% threshold."
    att_lines = [
        f"Classes Attended: {att.attended_classes if att else 0} / {att.total_classes if att else 0} ({att_pct}%)",
        f"Attendance Status: {att_info.get('status', 'N/A')}",
        f"Recommended Action: {action}"
    ]
    for line in att_lines:
        y -= 24
        pdf.drawString(55, y, line)

    y -= 42
    pdf.setFont("Helvetica-Bold", 13)
    pdf.drawString(45, y, "3. Placement Readiness Evaluation")
    pdf.line(45, y - 5, width - 45, y - 5)

    pdf.setFont("Helvetica", 11)
    place_lines = [
        f"Aptitude Score: {prof.aptitude_score if prof else 0} / 100",
        f"Coding Problems Solved: {prof.coding_problems_solved if prof else 0}",
        f"Certifications Earned: {prof.certifications_count if prof else 0}",
        f"Overall Readiness Score: {prof.readiness_score if prof else 0} / 100",
        f"Placement Risk Category: {prof.risk_status if prof else 'N/A'}"
    ]
    for line in place_lines:
        y -= 24
        pdf.drawString(55, y, line)

    pdf.setFont("Helvetica-Oblique", 9)
    pdf.setFillColorRGB(0.4, 0.4, 0.4)
    pdf.drawString(45, 45, "Generated automatically by UniPulse Academic & Placement Analytics Portal.")

    pdf.save()
    buffer.seek(0)

    return StreamingResponse(
        buffer,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={roll_no}_UniPulse_Report.pdf"}
    )