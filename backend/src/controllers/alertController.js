const AlertModel  = require("../models/Alert");
const pool        = require("../config/db");

// ── GET /alerts ───────────────────────────────────────────
const getAlerts = async (req, res) => {
  try {
    const alerts = await AlertModel.findByUser(req.user.id);
    res.json(alerts);
  } catch (e) {
    res.status(500).json({ detail: e.message });
  }
};

// ── PATCH /alerts/:id/read ────────────────────────────────
const markRead = async (req, res) => {
  try {
    const row = await AlertModel.markRead(req.params.id, req.user.id);
    res.json(row);
  } catch (e) {
    res.status(500).json({ detail: e.message });
  }
};

// ── POST /alerts/:id/send-to-doctor ──────────────────────
const sendToDoctor = async (req, res) => {
  try {
    const alertId = req.params.id;
    const userId  = req.user.id;

    // 1. Load the alert
    const { rows: alertRows } = await pool.query(
      `SELECT * FROM alerts WHERE id = $1`,
      [alertId]
    );
    if (!alertRows.length) {
      return res.status(404).json({ detail: "Alert not found." });
    }
    const alertRow = alertRows[0];

    // 2. Get caregiver info
    const { rows: userRows } = await pool.query(
      `SELECT name, email FROM users WHERE id = $1`,
      [userId]
    );
    const caregiver = userRows[0] || { name: "Caregiver", email: "" };

    // 3. Find doctor email
    let doctor = null;
    if (alertRow.home_id) {
      const { rows } = await pool.query(
        `SELECT name, email, phone FROM home_contacts
         WHERE home_id = $1 AND type = 'doctor' AND email IS NOT NULL
         LIMIT 1`,
        [alertRow.home_id]
      );
      if (rows.length) doctor = rows[0];
    }

    if (!doctor) {
      const { rows } = await pool.query(
        `SELECT hc.name, hc.email, hc.phone
         FROM home_contacts hc
         JOIN homes h ON h.id = hc.home_id
         WHERE h.user_id = $1 AND hc.type = 'doctor' AND hc.email IS NOT NULL
         LIMIT 1`,
        [userId]
      );
      if (rows.length) doctor = rows[0];
    }

    if (!doctor) {
      return res.status(400).json({
        detail: "No doctor email found. Please add a doctor contact in the Data page.",
      });
    }

    // 4. Try to send email (non-fatal)
    const smtpUser = process.env.SMTP_USER;
    const smtpPass = process.env.SMTP_PASS;
    let emailSent = false;

    if (smtpUser && smtpPass && smtpUser.includes('@')) {
      try {
        const transporter = require("../config/mailer");
        const subject = `[ElderGuard] ⚠️ ${alertRow.anomaly_count} Anomalies Detected — ${alertRow.home_name || 'Unknown'}`;
        const text = `Dear Dr. ${doctor.name},\n\nThis alert was sent by ${caregiver.name}.\n\nHome: ${alertRow.home_name}\nAnomalies: ${alertRow.anomaly_count}\nTotal Days: ${alertRow.total_days}\n\nPlease review the patient's activity patterns.\n\nSent via ElderGuard`;
        
        await transporter.sendMail({
          from:    `"ElderGuard" <${smtpUser}>`,
          to:      doctor.email,
          subject,
          text,
        });
        emailSent = true;
        console.log(`[alert] Email sent to Dr. ${doctor.name} <${doctor.email}>`);
      } catch (emailErr) {
        console.warn("[alert] Email failed (non-fatal):", emailErr.message);
      }
    } else {
      console.warn("[alert] SMTP not configured — skipping email");
    }

    return res.json({
      message: emailSent
        ? `Email sent to Dr. ${doctor.name} (${doctor.email})`
        : `Alert recorded. Email not sent (SMTP not configured). Doctor: ${doctor.name}`,
    });

  } catch (e) {
    console.error("[alert] sendToDoctor error:", e.message);
    return res.status(500).json({ detail: e.message });
  }
};

module.exports = { getAlerts, markRead, sendToDoctor };