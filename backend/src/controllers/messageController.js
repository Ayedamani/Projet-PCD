// src/api/controllers/messageController.js
const pool    = require("../config/db");
const Message = require("../models/Message");

// ─────────────────────────────────────────────────────────
// POST /messages
// ─────────────────────────────────────────────────────────
const send = async (req, res) => {
  const senderRole = req.user.role;

  // ── DOCTOR replying in-app ────────────────────────────
  if (senderRole === "doctor") {
    const { analysis_result_id, body, recipient_type } = req.body;
    if (!analysis_result_id || !body?.trim()) {
      return res.status(400).json({ detail: "analysis_result_id and body are required." });
    }
    try {
      const message = await Message.create({
        sender_id:          req.user.id,
        analysis_result_id: Number(analysis_result_id),
        body:               body.trim(),
        recipient_type:     recipient_type || "caregiver",
        recipient_email:    null,
        recipient_name:     null,
      });
      return res.status(201).json(message);
    } catch (err) {
      console.error("❌ DB ERROR:", err);
      return res.status(500).json({ detail: "Failed to save reply.", error: err.message });
    }
  }

  // ── CAREGIVER flow ────────────────────────────────────
  const { analysis_result_id, note, body, recipient_type } = req.body;
  if (!analysis_result_id) {
    return res.status(400).json({ detail: "analysis_result_id is required." });
  }

  // Caregiver sending to family or any non-doctor
  if (recipient_type && body && recipient_type !== "doctor") {
    try {
      const message = await Message.create({
        sender_id:          req.user.id,
        analysis_result_id: Number(analysis_result_id),
        body:               body.trim(),
        recipient_type,
        recipient_email:    null,
        recipient_name:     null,
      });
      return res.status(201).json(message);
    } catch (err) {
      console.error("caregiver message error:", err);
      return res.status(500).json({ detail: "Failed to save message." });
    }
  }

  // ── CAREGIVER → DOCTOR (email optional, message always saved) ──
  try {
    const { rows: resultRows } = await pool.query(
      `SELECT ar.*, d.file_name, d.home_id, h.name AS home_name
       FROM analysis_results ar
       JOIN datasets d ON d.id = ar.dataset_id
       JOIN homes    h ON h.id = d.home_id
       WHERE ar.id = $1`,
      [analysis_result_id]
    );
    if (!resultRows.length) {
      return res.status(404).json({ detail: "Analysis result not found." });
    }
    const result = resultRows[0];

    // Try to find doctor contact (optional)
    const { rows: contactRows } = await pool.query(
      `SELECT * FROM home_contacts WHERE home_id = $1 AND type = 'doctor' LIMIT 1`,
      [result.home_id]
    );
    const doctor = contactRows[0] || null;

    const messageBody = note || body || `Alert sent for ${result.total_anomalies} anomalies at ${result.home_name}`;

    // Try to send email (completely non-fatal)
    if (doctor?.email && process.env.SMTP_USER && process.env.SMTP_PASS) {
      try {
        const transporter = require("../config/mailer");
        await transporter.sendMail({
          from:    `"ElderGuard" <${process.env.SMTP_USER}>`,
          to:      doctor.email,
          subject: `⚠️ ElderGuard Alert — ${result.total_anomalies} anomalies at ${result.home_name}`,
          text:    messageBody,
        });
        console.log(`[messageController] Email sent to ${doctor.email}`);
      } catch (emailErr) {
        console.warn("[messageController] Email failed (non-fatal):", emailErr.message);
      }
    }

    // Always save message to DB
    const message = await Message.create({
      sender_id:          req.user.id,
      analysis_result_id: Number(analysis_result_id),
      body:               messageBody,
      recipient_type:     "doctor",
      recipient_email:    doctor?.email || null,
      recipient_name:     doctor?.name  || null,
    });

    return res.status(201).json({
      message:   "Message saved successfully.",
      recipient: doctor?.email || "no email configured",
      record:    message,
    });

  } catch (err) {
    console.error("[messageController] send error:", err.message);
    return res.status(500).json({ detail: "Failed to send message.", error: err.message });
  }
};

// ─────────────────────────────────────────────────────────
// GET /messages/thread/:resultId
// ─────────────────────────────────────────────────────────
const getThread = async (req, res) => {
  try {
    const resultId = Number(req.params.resultId);
    if (isNaN(resultId)) {
      return res.status(400).json({ detail: "Invalid result ID." });
    }
    const thread = await Message.getThread(resultId);
    res.json(thread);
  } catch (err) {
    console.error("[messageController] getThread error:", err.message);
    res.status(500).json({ detail: "Failed to fetch thread.", error: err.message });
  }
};

// ─────────────────────────────────────────────────────────
// PATCH /messages/:id/read
// ─────────────────────────────────────────────────────────
const markRead = async (req, res) => {
  try {
    const msg = await Message.markRead(req.params.id);
    if (!msg) return res.status(404).json({ detail: "Message not found." });
    res.json(msg);
  } catch (err) {
    console.error("[messageController] markRead error:", err.message);
    res.status(500).json({ detail: "Failed to mark as read." });
  }
};

module.exports = { send, getThread, markRead };