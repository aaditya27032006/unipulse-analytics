from sqlalchemy import Column, Integer, String, Float, ForeignKey, DateTime
from sqlalchemy.sql import func
from app.database import Base

class Student(Base):
    __tablename__ = "students"

    student_id = Column(Integer, primary_key=True, index=True)
    roll_no = Column(String(30), unique=True, index=True, nullable=False)
    full_name = Column(String(100), nullable=False)
    department = Column(String(50), nullable=False)
    semester = Column(Integer, nullable=False)
    current_cgpa = Column(Float, default=0.0)

class Attendance(Base):
    __tablename__ = "attendance"

    attendance_id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.student_id", ondelete="CASCADE"))
    course_code = Column(String(20), nullable=False)
    total_classes = Column(Integer, nullable=False)
    attended_classes = Column(Integer, nullable=False)
    last_updated = Column(DateTime(timezone=True), server_default=func.now())

class PlacementProfile(Base):
    __tablename__ = "placement_profiles"

    profile_id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.student_id", ondelete="CASCADE"), unique=True)
    aptitude_score = Column(Float, default=0.0)
    coding_problems_solved = Column(Integer, default=0)
    certifications_count = Column(Integer, default=0)
    readiness_score = Column(Float, default=0.0)
    risk_status = Column(String(20), default="Low Risk")