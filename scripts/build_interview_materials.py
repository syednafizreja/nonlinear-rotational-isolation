#!/usr/bin/env python3
"""Build the interview deck and candidate study guide from verified results."""
from __future__ import annotations

import json
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfbase import pdfmetrics
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
)


ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results_elcentro" / "results.json"
OPENSEES_RESULTS = ROOT / "results_opensees_elcentro" / "results.json"
PPTX_OUTPUT = ROOT / "Interview_Presentation.pptx"
PDF_OUTPUT = ROOT / "Candidate_Study_Guide.pdf"

NAVY = RGBColor(9, 14, 24)
PANEL = RGBColor(18, 27, 43)
WHITE = RGBColor(244, 241, 234)
CYAN = RGBColor(159, 216, 220)
SAND = RGBColor(210, 192, 160)
ORANGE = RGBColor(224, 138, 104)
MUTED = RGBColor(166, 178, 190)


def load_results():
    data = json.loads(RESULTS.read_text(encoding="utf-8"))
    opensees = json.loads(OPENSEES_RESULTS.read_text(encoding="utf-8"))
    data = dict(data)
    data["fixed_base"] = opensees["fixed_base"]
    data["rate_independent_parameters"] = opensees["rate_independent_parameters"]
    data["rate_independent_response"] = opensees["rate_independent_response"]
    data["rate_dependent_parameters_same_spring"] = opensees[
        "rate_dependent_parameters_same_spring"
    ]
    data["rate_dependent_response_same_spring"] = opensees[
        "rate_dependent_response_same_spring"
    ]
    data["rate_dependent_retuned_parameters"] = opensees[
        "rate_dependent_retuned_parameters"
    ]
    data["rate_dependent_retuned_response"] = opensees[
        "rate_dependent_retuned_response"
    ]
    data["numerical"] = {
        "max_equilibrium_force_residual_N": max(
            opensees["equilibrium"][key]
            for key in (
                "rate_independent_max_force_residual_N",
                "rate_dependent_same_spring_max_force_residual_N",
                "rate_dependent_retuned_max_force_residual_N",
            )
        ),
        "max_equilibrium_moment_residual_Nm": max(
            opensees["equilibrium"][key]
            for key in (
                "rate_independent_max_moment_residual_Nm",
                "rate_dependent_same_spring_max_moment_residual_Nm",
                "rate_dependent_retuned_max_moment_residual_Nm",
            )
        ),
        "max_newton_iterations": opensees["equilibrium"][
            "maximum_newton_iterations"
        ],
    }
    data["opensees"] = opensees
    fixed = data["fixed_base"]
    ri = data["rate_independent_response"]
    rd_same = data["rate_dependent_response_same_spring"]
    rd_tuned = data["rate_dependent_retuned_response"]
    convergence = data["time_step_check_half_vs_full"]
    return data, fixed, ri, rd_same, rd_tuned, convergence


def sensitivity_summary(data):
    cases = data["opensees"]["parameter_sensitivity"]["cases"]
    stiffness_cases = [
        case for case in cases if case["varied_parameter"] == "Ktheta"
    ]
    return {
        "minimum_moment_reduction_percent": min(
            case["base_moment_reduction_percent"] for case in cases
        ),
        "maximum_moment_reduction_percent": max(
            case["base_moment_reduction_percent"] for case in cases
        ),
        "minimum_stiffness_displacement_difference_percent": min(
            case["top_displacement_difference_percent"]
            for case in stiffness_cases
        ),
        "maximum_stiffness_displacement_difference_percent": max(
            case["top_displacement_difference_percent"]
            for case in stiffness_cases
        ),
        "minimum_stiffness_moment_reduction_percent": min(
            case["base_moment_reduction_percent"]
            for case in stiffness_cases
        ),
        "maximum_stiffness_moment_reduction_percent": max(
            case["base_moment_reduction_percent"]
            for case in stiffness_cases
        ),
    }


def set_text(shape, text, size, color=WHITE, bold=False, align=PP_ALIGN.LEFT):
    frame = shape.text_frame
    frame.clear()
    frame.word_wrap = True
    paragraph = frame.paragraphs[0]
    paragraph.text = text
    paragraph.font.name = "Aptos"
    paragraph.font.size = Pt(size)
    paragraph.font.bold = bold
    paragraph.font.color.rgb = color
    paragraph.alignment = align
    return frame


def add_box(slide, x, y, w, h, text, title=False, accent=CYAN):
    box = slide.shapes.add_shape(1, Inches(x), Inches(y), Inches(w), Inches(h))
    box.fill.solid()
    box.fill.fore_color.rgb = PANEL
    box.line.color.rgb = accent
    box.text_frame.margin_left = Inches(0.18)
    box.text_frame.margin_right = Inches(0.18)
    box.text_frame.margin_top = Inches(0.12)
    set_text(
        box,
        text,
        18 if title else 14,
        WHITE if title else MUTED,
        bold=title,
    )
    return box


def add_header(slide, section, title):
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = NAVY
    eyebrow = slide.shapes.add_textbox(Inches(0.65), Inches(0.35), Inches(12.0), Inches(0.35))
    set_text(eyebrow, section.upper(), 11, CYAN, bold=True)
    heading = slide.shapes.add_textbox(Inches(0.65), Inches(0.82), Inches(12.0), Inches(0.75))
    set_text(heading, title, 28, WHITE, bold=True)


def add_footer(slide, number):
    footer = slide.shapes.add_textbox(Inches(12.35), Inches(7.05), Inches(0.45), Inches(0.25))
    set_text(footer, str(number), 10, MUTED, align=PP_ALIGN.RIGHT)


def add_bullets(slide, items, x=0.75, y=1.65, w=5.9, h=4.9, size=16):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    frame = box.text_frame
    frame.clear()
    frame.word_wrap = True
    for index, item in enumerate(items):
        p = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        p.text = item
        p.level = 0
        p.font.name = "Aptos"
        p.font.size = Pt(size)
        p.font.color.rgb = MUTED
        p.space_after = Pt(12)
    return box


def build_presentation(data, fixed, ri, rd_same, rd_tuned, convergence):
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]
    sensitivity = sensitivity_summary(data)

    slide = prs.slides.add_slide(blank)
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = NAVY
    title = slide.shapes.add_textbox(Inches(0.75), Inches(1.25), Inches(11.8), Inches(1.9))
    set_text(title, "Nonlinear rotational isolation", 36, WHITE, bold=True)
    subtitle = slide.shapes.add_textbox(Inches(0.75), Inches(3.15), Inches(11.4), Inches(1.2))
    set_text(subtitle, "4,000 kg  |  5 m  |  T = 4 s  |  2% damping  |  El Centro N-S", 20, CYAN)
    name = slide.shapes.add_textbox(Inches(0.75), Inches(5.9), Inches(11.4), Inches(0.45))
    set_text(name, "Syed Nafiz Reja Hasib  /  Final-stage interview", 14, MUTED)

    slide = prs.slides.add_slide(blank)
    add_header(slide, "01 / Problem framing", "Meet the peak-displacement constraint")
    add_bullets(slide, [
        "Given: m = 4,000 kg, h = 5 m, T_fixed = 4.0 s, zeta = 2%.",
        "Required: 35–60% reduction in peak transmitted base moment.",
        "Constraint: peak top displacement remains fixed-base.",
        "Choice: add a nonlinear rotational spring at the fictitious base.",
    ])
    add_box(slide, 7.15, 1.75, 5.35, 1.15,
            "Target design\n48% moment reduction — inside the 35–60% band",
            title=True, accent=ORANGE)
    add_box(slide, 7.15, 3.15, 5.35, 1.15,
            f"Fixed peak\nu = {fixed['peak_top_displacement_m']:.5f} m",
            title=True)
    add_footer(slide, 2)

    slide = prs.slides.add_slide(blank)
    add_header(slide, "02 / Mechanical model", "One lateral coordinate plus one massless rotation")
    add_bullets(slide, [
        "Full mass lumped at the top.",
        "Massless cantilever-equivalent member.",
        "Linear lateral stiffness and damping.",
        "Rotational spring and optional dashpot at the base.",
        "Planar, in-plane SDOF response.",
    ])
    add_box(slide, 7.15, 1.75, 5.35, 2.15,
            "Kinematic compatibility\nu = delta + h theta\n\nTop = member flexure + base-rotation contribution",
            title=True)
    add_footer(slide, 3)

    slide = prs.slides.add_slide(blank)
    add_header(slide, "03 / Fixed-base reference", "Derive k and c from the specified period")
    add_box(slide, 0.75, 1.65, 3.7, 1.45,
            "omega_n = 2 pi / T\n= 1.5708 rad/s", title=True)
    add_box(slide, 4.85, 1.65, 3.7, 1.45,
            "k_s = m omega_n^2\n= 9.87 kN/m", title=True)
    add_box(slide, 8.95, 1.65, 3.7, 1.45,
            "c_s = 2 zeta m omega_n\n= 251.3 N s/m", title=True)
    add_box(slide, 2.25, 3.65, 8.9, 1.55,
            "Fixed-base equation\nm(u_ddot + a_g) + c_s u_dot + k_s u = 0",
            title=True, accent=SAND)
    add_footer(slide, 4)

    slide = prs.slides.add_slide(blank)
    add_header(slide, "04 / Isolated equations", "Release theta and enforce rotational equilibrium")
    add_box(slide, 0.75, 1.65, 11.8, 3.35,
            "u = delta + h theta\n"
            "m(u_ddot + a_g) + c_s delta_dot + k_s delta = 0\n"
            "M_spring(theta, history) + c_theta theta_dot\n"
            "    - h(c_s delta_dot + k_s delta) = 0",
            title=True)
    add_bullets(slide, [
        "Fixed base: theta = 0, so u = delta.",
        "Isolated base: theta is a massless algebraic rotational coordinate.",
        "The rate-independent term is M_h(theta, history).",
        "The bonus rate-dependent term is M_h + c_theta theta_dot.",
    ], x=7.15, y=4.95, w=5.35, h=1.8, size=13)
    add_footer(slide, 5)

    ri_params = data["rate_independent_parameters"]
    slide = prs.slides.add_slide(blank)
    add_header(slide, "05 / Constitutive model", "Bilinear kinematic hardening")
    add_box(slide, 0.75, 1.75, 3.8, 1.25,
            f"K_theta\n{ri_params['Ktheta_Nm_per_rad']/1000:.2f} kN m/rad", title=True)
    add_box(slide, 4.75, 1.75, 3.8, 1.25,
            f"M_y\n{ri_params['My_Nm']/1000:.3f} kN m", title=True)
    add_box(slide, 8.75, 1.75, 3.8, 1.25,
            "alpha\n0.05 = post-yield / initial stiffness", title=True)
    add_box(slide, 1.25, 3.55, 10.8, 1.65,
            "Kinematic hardening return map\n"
            "xi_trial = K_theta(theta-p_old)-H p_old\n"
            "H = alpha K_theta/(1-alpha)",
            title=True, accent=ORANGE)
    add_bullets(slide, [
        "Elastic inside yield surface.",
        "Plastic correction normal to the shifted surface.",
        "Reversal and unloading use stored plastic rotation.",
    ], y=5.55, w=11.6, h=1.2, size=14)
    add_footer(slide, 6)

    slide = prs.slides.add_slide(blank)
    add_header(slide, "06 / OpenSeesPy solution", "Newmark + Newton + equilibrium checks")
    add_bullets(slide, [
        "2D, three-DOF nodes; the 4,000 kg mass is at the top node.",
        "A rigid link maps base rotation into member deformation.",
        "Steel01 models the base spring; UniformExcitation applies the record.",
        "Newmark average acceleration and Newton equilibrium iterations.",
        "Least-squares parameter evaluations run the OpenSees model.",
    ])
    numerical = data["numerical"]
    add_box(slide, 7.15, 1.75, 5.35, 1.15,
            f"Max force residual\n{numerical['max_equilibrium_force_residual_N']:.2e} N",
            title=True)
    add_box(slide, 7.15, 3.15, 5.35, 1.15,
            f"Max moment residual\n{numerical['max_equilibrium_moment_residual_Nm']:.2e} N m",
            title=True)
    add_box(slide, 7.15, 4.55, 5.35, 1.15,
            f"Newton iterations\nmaximum {numerical['max_newton_iterations']}",
            title=True)
    add_footer(slide, 7)

    slide = prs.slides.add_slide(blank)
    add_header(slide, "07 / Parameter tuning", "Two residuals, two bounded parameters")
    add_box(slide, 0.75, 1.75, 11.8, 2.2,
            "K_theta = k_factor h^2 k_s\n"
            "M_y = my_ratio peak_fixed_moment\n\n"
            "r1 = u_peak/u_fixed_peak - 1\n"
            "r2 = 1 - M_peak/M_fixed_peak - 0.48",
            title=True)
    add_bullets(slide, [
        "Bounded least-squares calls OpenSeesPy in log coordinates from two starting points.",
        "The 48% target is inside the allowed band; acceptance checks the physical residuals.",
        f"Unretuned K_theta +/-20%: moment reduction "
        f"{sensitivity['minimum_stiffness_moment_reduction_percent']:.2f}-"
        f"{sensitivity['maximum_stiffness_moment_reduction_percent']:.2f}%, "
        f"but displacement changes "
        f"{sensitivity['minimum_stiffness_displacement_difference_percent']:.2f}-"
        f"{sensitivity['maximum_stiffness_displacement_difference_percent']:.2f}%.",
    ], y=4.35, w=11.8, h=2.1, size=15)
    add_footer(slide, 8)

    slide = prs.slides.add_slide(blank)
    add_header(slide, "08 / El Centro result", "Matched displacement, 48% moment relief")
    add_box(slide, 0.75, 1.75, 3.7, 2.25,
            "Fixed base\n"
            f"u_peak = {fixed['peak_top_displacement_m']:.5f} m\n"
            f"M_peak = {fixed['peak_base_moment_kNm']:.5f} kN m",
            title=True)
    add_box(slide, 4.8, 1.75, 3.7, 2.25,
            "Rate-independent\n"
            f"u_peak = {ri['peak_top_displacement_m']:.5f} m\n"
            f"M_peak = {ri['peak_base_moment_kNm']:.5f} kN m",
            title=True, accent=ORANGE)
    add_box(slide, 8.85, 1.75, 3.7, 2.25,
            "Reduction\n"
            f"{ri['base_moment_reduction_percent']:.2f}%\n"
            f"u difference = {ri['top_displacement_difference_percent']:.3e}%",
            title=True, accent=CYAN)
    add_footer(slide, 9)

    slide = prs.slides.add_slide(blank)
    add_header(slide, "09 / OpenSeesPy response", "Moment-displacement and spring constitutive loops")
    slide.shapes.add_picture(
        str(ROOT / "results_opensees_elcentro" / "opensees_comparison.png"),
        Inches(0.75),
        Inches(1.55),
        width=Inches(11.8),
    )
    add_bullets(slide, [
        "Left: displacement histories. Centre: total transmitted device moment. Right: hysteretic spring moment only.",
    ], x=0.75, y=5.45, w=11.8, h=0.75, size=13)
    add_footer(slide, 10)

    rd_params = data["rate_dependent_retuned_parameters"]
    slide = prs.slides.add_slide(blank)
    add_header(slide, "10 / Rate-dependent bonus", "A dashpot changes the response; retuning restores targets")
    add_box(slide, 0.75, 1.75, 5.6, 2.35,
            "Same spring parameters\n"
            f"C_theta = {data['rate_dependent_parameters_same_spring']['Ctheta_Nms_per_rad']/1000:.3f} kN m s/rad\n"
            f"u peak = {rd_same['peak_top_displacement_m']:.5f} m\n"
            f"M reduction = {rd_same['base_moment_reduction_percent']:.2f}%\n"
            f"u change = {rd_same['top_displacement_difference_percent']:.2f}%",
            title=True)
    add_box(slide, 6.95, 1.75, 5.6, 2.35,
            "Retuned rate-dependent\n"
            f"K_theta = {rd_params['Ktheta_Nm_per_rad']/1000:.2f} kN m/rad\n"
            f"M_y = {rd_params['My_Nm']/1000:.3f} kN m\n"
            f"C_theta = {rd_params['Ctheta_Nms_per_rad']/1000:.3f} kN m s/rad\n"
            f"M reduction = {rd_tuned['base_moment_reduction_percent']:.2f}%",
            title=True, accent=ORANGE)
    add_bullets(slide, [
        "The linear dashpot is parallel to the spring.",
        "It is not a Perzyna viscoplastic model.",
        "The comparison isolates rate dependence versus retuning.",
    ], y=4.55, w=11.8, h=1.4, size=14)
    add_footer(slide, 11)

    slide = prs.slides.add_slide(blank)
    add_header(slide, "11 / Robustness", "Half-step convergence")
    add_box(slide, 0.75, 1.75, 5.6, 3.35,
            "Rate-independent\n"
            f"u_peak change = {convergence['RI_peak_displacement_change_percent']:.4f}%\n"
            f"M_peak change = {convergence['RI_peak_moment_change_percent']:.4f}%\n\n"
            "Retuned rate-dependent\n"
            f"u_peak change = {convergence['RD_retuned_peak_displacement_change_percent']:.4f}%\n"
            f"M_peak change = {convergence['RD_retuned_peak_moment_change_percent']:.4f}%",
            title=True)
    add_bullets(slide, [
        "Python/Newmark reference check: 0.02 s vs 0.01 s with fixed parameters.",
        "Small changes support numerical convergence.",
        "OpenSees histories also match the independent solver closely.",
        "Neither check validates a physical device.",
    ], x=6.95, y=1.75, w=5.6, h=3.35, size=16)
    add_footer(slide, 12)

    slide = prs.slides.add_slide(blank)
    add_header(slide, "12 / Critical assessment", "State limitations before discussing success")
    add_bullets(slide, [
        "No member mass or base rotational inertia.",
        "No P-delta stiffness or axial load path.",
        "No device stroke or strength limit.",
        "No experimental spring calibration.",
        "One earthquake record; no cross-record validation.",
        "Record ends before full free-vibration decay.",
    ], h=4.4)
    add_box(slide, 7.15, 1.75, 5.35, 3.8,
            "Physical consistency check\n"
            "k_s interpreted as 5 m cantilever stiffness gives\n"
            "EI ~ 411 kN m^2\n"
            "Euler load ~ 40.6 kN\n"
            "Mass weight ~ 39.2 kN\n\n"
            "This is a P-delta question, not proof of instability.",
            title=True, accent=SAND)
    add_footer(slide, 13)

    slide = prs.slides.add_slide(blank)
    add_header(slide, "13 / AI disclosure", "Declare assistance and retain engineering judgment")
    add_bullets(slide, [
        "AI helped implement the Python reference and OpenSeesPy model.",
        "AI helped implement tuning, sensitivity analysis, tests, and plots.",
        "AI drafted portions of the explanatory text and presentation.",
        "I must be able to explain the equations, assumptions, residuals, and results.",
        "Every reported conclusion must be explainable without AI.",
    ], h=4.8)
    add_box(slide, 7.15, 1.75, 5.35, 2.15,
            "Final check\n"
            "Why is 48% valid?\n"
            "What changes between fixed and isolated models?\n"
            "What are the limits?",
            title=True, accent=ORANGE)
    add_footer(slide, 14)

    slide = prs.slides.add_slide(blank)
    add_header(slide, "14 / Conclusion", "One record supports one defensible numerical result")
    add_box(slide, 1.2, 1.75, 10.9, 2.2,
            "The tuned spring keeps\n"
            f"{fixed['peak_top_displacement_m']:.5f} m peak top displacement\n"
            "and reduces 9.77 to 5.08 kN m\n"
            f"= {ri['base_moment_reduction_percent']:.2f}%",
            title=True, accent=CYAN)
    add_bullets(slide, [
        "Next: defined beam-column P-delta model.",
        "Next: cyclic spring calibration and device limits.",
        "Next: frozen parameters tested on independent records.",
    ], y=4.55, w=11.8, h=1.5, size=16)
    add_footer(slide, 15)

    prs.save(PPTX_OUTPUT)


def register_fonts():
    candidates = [
        (r"C:\Windows\Fonts\aptos.ttf", "Aptos"),
        (r"C:\Windows\Fonts\arial.ttf", "Arial"),
    ]
    for path, name in candidates:
        font = Path(path)
        if font.exists():
            pdfmetrics.registerFont(TTFont(name, str(font)))
            return name
    return "Helvetica"


def build_study_guide(data, fixed, ri, rd_same, rd_tuned, convergence):
    font = register_fonts()
    styles = getSampleStyleSheet()
    styles["Normal"].fontName = font
    styles["Normal"].fontSize = 10
    styles["Normal"].leading = 14
    styles["Title"].fontName = font
    styles["Heading1"].fontName = font
    styles["Heading2"].fontName = font
    ri_params = data["rate_independent_parameters"]
    rd_params = data["rate_dependent_retuned_parameters"]
    sensitivity = sensitivity_summary(data)

    story = [
        Paragraph("Nonlinear Rotational Isolation", styles["Title"]),
        Spacer(1, 4 * mm),
        Paragraph("Interview preparation guide / El Centro north-south demonstration", styles["Heading2"]),
        Spacer(1, 8 * mm),
        Paragraph(
            f"<b>Core result:</b> the tuned rate-independent spring matches the fixed-base "
            f"peak top displacement of {fixed['peak_top_displacement_m']:.5f} m and reduces "
            f"peak base moment from {fixed['peak_base_moment_kNm']:.5f} to "
            f"{ri['peak_base_moment_kNm']:.5f} kN m, a "
            f"{ri['base_moment_reduction_percent']:.2f}% reduction.",
            styles["Normal"],
        ),
        PageBreak(),
        Paragraph("1. State the task precisely", styles["Heading1"]),
        Paragraph(
            "The structure is a 4,000 kg lumped mass at the top of a 5 m member. "
            "The fixed-base period is 4.0 s and the equivalent viscous damping ratio is 2%. "
            "Under lateral ground acceleration, the design must keep the peak top displacement "
            "equal to the fixed-base reference while reducing peak base moment by at least 35% "
            "and no more than 60%.",
            styles["Normal"],
        ),
        Paragraph("<b>Practice answer:</b> I used a planar 2D SDOF model because the task supplies one mass, one height, period, damping, and no section or mass distribution.", styles["Normal"]),
        PageBreak(),
        Paragraph("2. Fixed-base equations", styles["Heading1"]),
        Paragraph("omega_n = 2 pi/T = 1.5708 rad/s", styles["Heading2"]),
        Paragraph("k_s = m omega_n^2 = 9,869.6 N/m", styles["Normal"]),
        Paragraph("c_s = 2 zeta m omega_n = 251.3 N s/m", styles["Normal"]),
        Paragraph("m(u_ddot + a_g) + c_s u_dot + k_s u = 0", styles["Heading2"]),
        Paragraph(
            "The fixed-base peak moment is h(c_s u_dot+k_s u). For the corrected El Centro "
            "north-south record, the peak top displacement is "
            f"{fixed['peak_top_displacement_m']:.5f} m and the peak moment is "
            f"{fixed['peak_base_moment_kNm']:.5f} kN m.",
            styles["Normal"],
        ),
        PageBreak(),
        Paragraph("3. Add base rotation", styles["Heading1"]),
        Paragraph("u = delta + h theta", styles["Heading2"]),
        Paragraph("m(u_ddot + a_g) + c_s delta_dot + k_s delta = 0", styles["Heading2"]),
        Paragraph(
            "M_spring(theta, history) + c_theta theta_dot "
            "- h(c_s delta_dot+k_s delta) = 0",
            styles["Heading2"],
        ),
        Paragraph(
            "The base coordinate is massless, so rotational equilibrium is algebraic at each "
            "time step. Setting theta = 0 recovers the fixed-base equations.",
            styles["Normal"],
        ),
        Paragraph("<b>Why moment can fall:</b> base rotation replaces part of member flexure without changing the total roof peak.", styles["Normal"]),
        PageBreak(),
        Paragraph("4. Bilinear spring", styles["Heading1"]),
        Paragraph(
            f"K_theta = {ri_params['Ktheta_Nm_per_rad']/1000:.2f} kN m/rad; "
            f"M_y = {ri_params['My_Nm']/1000:.3f} kN m; "
            f"alpha = {data['assumptions']['post_yield_ratio']:.2f}.",
            styles["Normal"],
        ),
        Paragraph(
            "The model uses plastic rotation p and kinematic hardening. "
            "Inside the yield surface, M_h = K_theta(theta-p). "
            "The trial yield function includes the back-stress H p, where "
            "H = alpha K_theta/(1-alpha).",
            styles["Normal"],
        ),
        Paragraph(
            "This is a compact, deterministic hysteresis model. It is not device test data.",
            styles["Normal"],
        ),
        PageBreak(),
        Paragraph("5. Time-history algorithm", styles["Heading1"]),
        Paragraph(
            f"The OpenSeesPy model uses {data['opensees']['engine']}, with the El Centro "
            "record applied through UniformExcitation. Newmark average acceleration "
            "uses beta=1/4 and gamma=1/2; Newton iterations enforce global equilibrium.",
            styles["Normal"],
        ),
        Paragraph(
            "The 2D model places the mass at the top node, connects a massless rigid arm "
            "to the rotational base spring, and represents member stiffness and damping "
            "with parallel zero-length elastic and viscous elements. Steel01 models the "
            "hysteretic base spring. The least-squares tuning loop runs OpenSees for each "
            "candidate parameter set.",
            styles["Normal"],
        ),
        Paragraph(
            f"Maximum force residual: {data['numerical']['max_equilibrium_force_residual_N']:.2e} N. "
            f"Maximum moment residual: {data['numerical']['max_equilibrium_moment_residual_Nm']:.2e} N m. "
            f"Maximum Newton iterations: {data['numerical']['max_newton_iterations']}.",
            styles["Normal"],
        ),
        Paragraph(
            "Against the independent Python/Newmark implementation, the OpenSees "
            f"rate-independent peak displacement differs by "
            f"{data['opensees']['cross_solver_against_python_newmark']['rate_independent_peak_displacement_difference_percent']:.4f}% "
            "and the peak device moment by "
            f"{data['opensees']['cross_solver_against_python_newmark']['rate_independent_peak_device_moment_difference_percent']:.4f}%.",
            styles["Normal"],
        ),
        PageBreak(),
        Paragraph("6. Parameter tuning", styles["Heading1"]),
        Paragraph("K_theta = k_factor h^2 k_s", styles["Heading2"]),
        Paragraph("M_y = my_ratio peak_fixed_moment", styles["Heading2"]),
        Paragraph(
            "Minimize r1 = u_peak/u_fixed_peak - 1 and "
            "r2 = 1-M_peak/M_fixed_peak-0.48 using bounded least squares "
            "in logarithmic parameter coordinates.",
            styles["Normal"],
        ),
        Paragraph(
            "The 48% target is a mid-range design choice. The code also checks the optimizer "
            "result directly instead of treating a successful status as sufficient.",
            styles["Normal"],
        ),
        Paragraph(
            "The unretuned one-factor study varies K_theta, M_y, and the post-yield ratio "
            "by plus or minus 20%. Every case remains in the required moment-reduction band "
            f"({sensitivity['minimum_moment_reduction_percent']:.2f}-"
            f"{sensitivity['maximum_moment_reduction_percent']:.2f}%). For K_theta, "
            f"the moment reduction is {sensitivity['minimum_stiffness_moment_reduction_percent']:.2f}-"
            f"{sensitivity['maximum_stiffness_moment_reduction_percent']:.2f}%, while top "
            f"displacement differs by {sensitivity['minimum_stiffness_displacement_difference_percent']:.2f}-"
            f"{sensitivity['maximum_stiffness_displacement_difference_percent']:.2f}%. "
            "These are same-record sensitivities, not cross-earthquake validation.",
            styles["Normal"],
        ),
        PageBreak(),
        Paragraph("7. Rate-independent and rate-dependent results", styles["Heading1"]),
        Paragraph(
            f"Fixed base: u_peak={fixed['peak_top_displacement_m']:.5f} m, "
            f"M_peak={fixed['peak_base_moment_kNm']:.5f} kN m.",
            styles["Normal"],
        ),
        Paragraph(
            f"Rate-independent: u_peak={ri['peak_top_displacement_m']:.5f} m, "
            f"M_peak={ri['peak_base_moment_kNm']:.5f} kN m, "
            f"reduction={ri['base_moment_reduction_percent']:.2f}%.",
            styles["Normal"],
        ),
        Paragraph(
            f"Same spring plus dashpot: u_peak={rd_same['peak_top_displacement_m']:.5f} m, "
            f"M_peak={rd_same['peak_base_moment_kNm']:.5f} kN m, "
            f"reduction={rd_same['base_moment_reduction_percent']:.2f}%, "
            f"top-displacement change={rd_same['top_displacement_difference_percent']:.2f}%.",
            styles["Normal"],
        ),
        Paragraph(
            f"Retuned rate-dependent: K_theta={rd_params['Ktheta_Nm_per_rad']/1000:.2f} kN m/rad, "
            f"M_y={rd_params['My_Nm']/1000:.3f} kN m, "
            f"C_theta={rd_params['Ctheta_Nms_per_rad']/1000:.3f} kN m s/rad, "
            f"M reduction={rd_tuned['base_moment_reduction_percent']:.2f}%.",
            styles["Normal"],
        ),
        PageBreak(),
        Paragraph("8. Numerical convergence and limitations", styles["Heading1"]),
        Paragraph(
            f"Half-step results for the rate-independent case: displacement change "
            f"{convergence['RI_peak_displacement_change_percent']:.4f}% and moment change "
            f"{convergence['RI_peak_moment_change_percent']:.4f}%. "
            f"For the retuned rate-dependent case: displacement change "
            f"{convergence['RD_retuned_peak_displacement_change_percent']:.4f}% and moment change "
            f"{convergence['RD_retuned_peak_moment_change_percent']:.4f}%.",
            styles["Normal"],
        ),
        Paragraph(
            "This is a record-specific numerical demonstrator, not a validated isolation device. "
            "It omits member mass and rotational inertia, P-delta, stroke and strength limits, "
            "experimental calibration, and independent-record validation.",
            styles["Normal"],
        ),
        PageBreak(),
        Paragraph("9. Questions to practise", styles["Heading1"]),
        Paragraph("<b>Why a lumped mass?</b> The task supplies mass and height but not mass distribution or section properties.", styles["Normal"]),
        Paragraph("<b>Why a 48% target?</b> It is inside the allowed band and provides a clear symmetric mid-range design objective.", styles["Normal"]),
        Paragraph("<b>Why can moment fall while displacement stays fixed?</b> u=delta+h theta lets base rotation replace member flexure.", styles["Normal"]),
        Paragraph("<b>Does this hold for every record?</b> No. Freeze these parameters and test independent records.", styles["Normal"]),
        Paragraph("<b>What is the strongest limitation?</b> A real beam-column model is required for P-delta, axial load path, and geometric stiffness.", styles["Normal"]),
        Paragraph("<b>What would you do next?</b> Calibrate or justify the spring constitutive law, add P-delta and strength checks, and repeat on a small record ensemble.", styles["Normal"]),
        PageBreak(),
        Paragraph("10. AI assistance disclosure", styles["Heading1"]),
        Paragraph(
            "AI help was used to implement the numerical routines, tuning, sensitivity analysis, plots, tests, "
            "the OpenSeesPy model, and portions of the explanatory text. All assumptions, "
            "equations, residual checks, and final conclusions must be reviewed and understood "
            "before presentation.",
            styles["Normal"],
        ),
        Paragraph(
            "The saved results and tests support this record-specific numerical demonstration, "
            "but they do not replace engineering judgment or experimental/independent validation.",
            styles["Normal"],
        ),
    ]

    doc = SimpleDocTemplate(
        str(PDF_OUTPUT),
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title="Nonlinear Rotational Isolation - Interview Preparation",
        author="Syed Nafiz Reja Hasib",
    )
    doc.build(story)


def main():
    data, fixed, ri, rd_same, rd_tuned, convergence = load_results()
    build_presentation(data, fixed, ri, rd_same, rd_tuned, convergence)
    build_study_guide(data, fixed, ri, rd_same, rd_tuned, convergence)
    print(PPTX_OUTPUT)
    print(PDF_OUTPUT)


if __name__ == "__main__":
    main()
