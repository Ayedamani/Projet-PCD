const express = require("express");
const router = express.Router();
const nodemailer = require("nodemailer");

router.post("/send-email", async (req, res) => {
  try {
    const { to, subject, text } = req.body;
    if (!to) return res.status(400).json({ error: "Missing 'to' field" });

    const transporter = nodemailer.createTransport({
      host: "smtp.gmail.com",
      port: 587,
      secure: false,
      auth: {
        user: process.env.SMTP_USER,
        pass: process.env.SMTP_PASS,
      },
    });

    await transporter.sendMail({
      from: `"ElderGuard" <${process.env.SMTP_USER}>`,
      to,
      subject: subject || "ElderGuard Notification",
      text,
    });

    console.log(`📧 Email sent to: ${to}`);
    res.status(200).json({ message: "Email sent successfully" });
  } catch (err) {
    console.error("❌ EMAIL ERROR:", err.message);
    res.status(500).json({ error: err.message });
  }
});

module.exports = router;