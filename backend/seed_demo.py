import json
from pathlib import Path

from sqlalchemy.orm import Session

from backend.auth import hash_password
from backend.config import settings
from backend.database import Document, QuizAttempt, Topic, User, init_db
from backend.ingestion import extract_chunks_with_metadata, index_document_chunks


SAMPLE_SYLLABUS = """Course Syllabus: Applied Physics & Thermodynamics

1. Thermodynamics & Laws of Heat
- Zeroth Law and Thermal Equilibrium
- First Law of Thermodynamics and Internal Energy
- Adiabatic and Isothermal Processes
- Carnot Cycle and Entropy

2. Electromagnetism & Maxwell Equations
- Gauss's Law for Electric and Magnetic Fields
- Faraday's Law of Electromagnetic Induction
- Lenz's Law and Eddy Currents
- Displacement Current and Maxwell's Equations

3. Wave Optics & Interference
- Huygens Principle and Wavefronts
- Young's Double-Slit Experiment
- Thin Film Interference
- Diffraction Grating and Resolving Power

4. Quantum Mechanics Foundations
- Photoelectric Effect and Photon Energy
- de Broglie Wavelength and Matter Waves
- Heisenberg Uncertainty Principle
- Particle in a 1D Potential Box
"""

SAMPLE_NOTES = """Chapter 1: Thermodynamics & Laws of Heat

Section 1.1: First Law of Thermodynamics
The First Law of Thermodynamics is a formulation of the conservation of energy adapted for thermodynamic processes. It states that the change in internal energy (dU) of a closed system equals the heat added to the system (Q) minus the work done by the system (W): dU = Q - W.
In an isothermal process, temperature remains constant, so for an ideal gas dU = 0 and Q = W.
In an adiabatic process, no heat is exchanged between the system and its surroundings (Q = 0). Therefore, dU = -W. When an ideal gas expands adiabatically, it does positive work on the surroundings, causing its internal energy and temperature to drop.

Section 1.2: Carnot Cycle and Entropy
The Carnot cycle is an idealized thermodynamic cycle consisting of two isothermal and two adiabatic reversible processes. The maximum theoretical efficiency of any heat engine operating between hot reservoir Th and cold reservoir Tc is eta = 1 - (Tc / Th), where temperatures are in Kelvin.
Entropy (S) is a state function measuring disorder; for any irreversible process in an isolated system, total entropy strictly increases (dS > 0).

\f
Chapter 2: Electromagnetism & Maxwell Equations

Section 2.1: Faraday's Law of Induction
Faraday's Law states that the induced electromotive force (EMF) in any closed circuit is equal to the negative rate of change of the magnetic flux through the circuit: EMF = -d(Phi_B)/dt.
Lenz's Law provides the physical meaning of the negative sign: the induced current always flows in a direction that opposes the change in magnetic flux that produced it, conserving energy.

Section 2.2: Displacement Current
Maxwell modified Ampere's Circuital Law by adding displacement current (Id = epsilon_0 * d(Phi_E)/dt) to account for changing electric fields between capacitor plates, completing the unification of electricity and magnetism.

\f
Chapter 3: Wave Optics & Interference

Section 3.1: Young's Double-Slit Experiment
In Young's Double-Slit Experiment, coherent light of wavelength lambda passes through two slits separated by distance d onto a screen at distance D. Constructive interference (bright fringes) occurs when path difference d * sin(theta) = m * lambda, for integer m. Destructive interference (dark fringes) occurs when path difference equals (m + 0.5) * lambda. The fringe width is beta = (lambda * D) / d.

\f
Chapter 4: Quantum Mechanics Foundations

Section 4.1: Photoelectric Effect & de Broglie Waves
Einstein explained the photoelectric effect by proposing that light consists of quanta (photons) with energy E = h * f. Electrons are emitted only if the incident frequency exceeds the threshold frequency f_0, regardless of intensity. The maximum kinetic energy of emitted electrons is K_max = h * f - phi, where phi is the work function.
Louis de Broglie proposed that every moving particle with momentum p has an associated matter wavelength lambda = h / p.
"""

SAMPLE_PAST_PAPER = """Past Exam Paper — Midterm & Finals Archive

Q1. Derive the relation between work done and internal energy change during an adiabatic expansion of an ideal gas using the First Law of Thermodynamics.
Q2. Calculate the Carnot efficiency of a heat engine operating between 600 K and 300 K, and explain why no real engine can exceed it.
Q3. State Faraday's Law of Electromagnetic Induction and explain how Lenz's Law enforces conservation of energy.
Q4. In Young's Double-Slit Experiment, how does fringe width change if the slit separation d is halved?
Q5. Explain why increasing light intensity below the threshold frequency fails to emit photoelectrons in the photoelectric effect.
Q6. An ideal gas undergoes an adiabatic compression. Does its temperature increase or decrease? Justify using Q = 0.
Q7. What is displacement current and why did Maxwell introduce it into Ampere's Law?
"""


def seed_demo_data(db: Session) -> User:
    """Create the demo student account (student@demo.com / demo123) and sample course files if missing."""
    init_db()
    demo_email = "student@demo.com"
    user = db.query(User).filter(User.email == demo_email).first()
    if not user:
        user = User(
            email=demo_email,
            name="Alex Rivera (Demo Student)",
            password_hash=hash_password("demo123"),
        )
        db.add(user)
        db.commit()
        db.refresh(user)

    # Seed sample documents and topics if the demo user has no topics yet
    existing_topics = db.query(Topic).filter(Topic.user_id == user.id).count()
    if existing_topics == 0:
        user_dir = Path(settings.UPLOAD_DIR) / f"user_{user.id}"
        user_dir.mkdir(parents=True, exist_ok=True)

        sample_files = [
            ("Physics_Syllabus.txt", "syllabus", SAMPLE_SYLLABUS),
            ("Physics_Notes.txt", "notes", SAMPLE_NOTES),
            ("Physics_Past_Papers.txt", "past_paper", SAMPLE_PAST_PAPER),
        ]

        for fname, dtype, content in sample_files:
            existing_doc = db.query(Document).filter(Document.user_id == user.id, Document.filename == fname).first()
            if existing_doc:
                continue
            fpath = user_dir / fname
            fpath.write_text(content, encoding="utf-8")
            chunks, page_count = extract_chunks_with_metadata(str(fpath), fname, dtype, user.id)
            doc_rec = Document(
                user_id=user.id,
                filename=fname,
                doc_type=dtype,
                file_path=str(fpath),
                page_count=page_count,
                chunk_count=len(chunks),
            )
            db.add(doc_rec)
            db.commit()
            db.refresh(doc_rec)
            index_document_chunks(user.id, doc_rec.id, chunks)

        # Seed structured topics with past paper frequencies
        seeded_topics = [
            (
                "Thermodynamics & Laws of Heat",
                [
                    "First Law of Thermodynamics and Internal Energy",
                    "Adiabatic and Isothermal Processes",
                    "Carnot Cycle and Entropy",
                ],
                3,
                "Scored 33% on initial diagnostic; missed adiabatic work sign convention (dU = -W) and Carnot Kelvin conversion.",
            ),
            (
                "Electromagnetism & Maxwell Equations",
                [
                    "Faraday's Law of Electromagnetic Induction",
                    "Lenz's Law and Eddy Currents",
                    "Displacement Current",
                ],
                2,
                "Scored 67% on initial diagnostic; review displacement current formula in capacitors.",
            ),
            (
                "Wave Optics & Interference",
                [
                    "Young's Double-Slit Experiment",
                    "Constructive & Destructive Interference",
                    "Fringe Width Formula",
                ],
                1,
                "Strong mastery (100% accuracy) across Young's double-slit fringe width questions.",
            ),
            (
                "Quantum Mechanics Foundations",
                [
                    "Photoelectric Effect and Threshold Frequency",
                    "de Broglie Wavelength",
                ],
                1,
                "Unattempted topic with exam weightage. Take a diagnostic quiz to establish a baseline.",
            ),
        ]

        topic_objs: list[Topic] = []
        for t_name, subs, freq, reason in seeded_topics:
            t = Topic(
                user_id=user.id,
                name=t_name,
                subtopics_json=json.dumps(subs),
                past_paper_frequency=freq,
                exam_weightage=round(1.0 + freq * 0.25, 2),
                diagnostic_reason=reason,
            )
            db.add(t)
            topic_objs.append(t)
        db.commit()
        for t in topic_objs:
            db.refresh(t)

        # Seed baseline quiz attempts so Gap Report & Progress Dashboard show rich initial data
        baseline_attempts = [
            (topic_objs[0], 1, 3, 1, 33.3),
            (topic_objs[1], 1, 3, 2, 66.7),
            (topic_objs[2], 1, 3, 3, 100.0),
        ]
        for topic_obj, att_num, total_q, correct_q, acc in baseline_attempts:
            db.add(
                QuizAttempt(
                    user_id=user.id,
                    topic_id=topic_obj.id,
                    attempt_number=att_num,
                    total_questions=total_q,
                    correct_answers=correct_q,
                    accuracy_pct=acc,
                    questions_json="[]",
                )
            )
        db.commit()

    return user
