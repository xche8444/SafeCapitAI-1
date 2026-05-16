import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  FaPhone, FaEnvelope, FaFax,
  FaTwitter, FaInstagram, FaLinkedin, FaGithub, FaDiscord,
  FaCheck, FaCopy, FaExternalLinkAlt, FaPaperPlane,
} from 'react-icons/fa';
import {
  CONTACT_INFO as RAW_CONTACT,
  SOCIAL_INFO as RAW_SOCIAL,
  CONTACT_NOTE,
  CONTACT_NOTE_HIGHLIGHTS,
  FORMSPREE_ID,
} from '../config/contactConfig';

/* ── Icons keyed by type / platform ── */
const ICON_MAP = {
  phone:     <FaPhone     className="text-blue-400 text-base"   />,
  email:     <FaEnvelope  className="text-violet-400 text-base" />,
  fax:       <FaFax       className="text-pink-400 text-base"   />,
  twitter:   <FaTwitter   className="text-sky-400 text-base"    />,
  instagram: <FaInstagram className="text-rose-400 text-base"   />,
  linkedin:  <FaLinkedin  className="text-sky-500 text-base"    />,
  github:    <FaGithub    className="text-slate-300 text-base"  />,
  discord:   <FaDiscord   className="text-indigo-400 text-base" />,
};

const CONTACT_INFO = RAW_CONTACT.map((c) => ({ ...c, icon: ICON_MAP[c.type]     }));
const SOCIAL_INFO  = RAW_SOCIAL.map((s)  => ({ ...s, icon: ICON_MAP[s.platform] }));

const ISSUE_TYPES = [
  'Technical Issue',
  'General Inquiry',
  'Customer Support',
  'Collaboration',
  'Other',
];

/* ── Copy button ── */
function CopyButton({ text }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      onClick={() => navigator.clipboard.writeText(text).then(() => {
        setCopied(true); setTimeout(() => setCopied(false), 2000);
      })}
      title="Copy"
      className="ml-1.5 p-1 rounded hover:bg-white/10 transition-colors flex-shrink-0"
    >
      {copied
        ? <FaCheck className="text-green-400 text-xs" />
        : <FaCopy className="text-muted-foreground text-xs" />}
    </button>
  );
}

/* ── Row renderer shared by both right-panel cards ── */
function InfoRow({ icon, label, value, href, sub, handle, socialHref }) {
  const displayValue = value ?? handle;
  const linkHref    = (href || socialHref) || null;
  const isEmpty     = !displayValue;

  return (
    <div className={`flex items-start gap-3 py-3 border-b border-white/5 last:border-0 ${isEmpty ? 'opacity-50' : ''}`}>
      <div className="w-8 h-8 rounded-lg bg-black/20 flex items-center justify-center flex-shrink-0 mt-0.5">
        {icon}
      </div>
      <div className="min-w-0 flex-1">
        <p className="text-xs text-white/50 uppercase tracking-wide font-medium mb-0.5">{label}</p>
        {isEmpty ? (
          <span className="text-sm text-white/30 italic">Coming soon</span>
        ) : (
          <div className="flex items-center">
            {linkHref ? (
              <a href={linkHref} target={linkHref.startsWith('http') ? '_blank' : undefined}
                rel="noopener noreferrer"
                className="text-sm text-white/90 font-medium hover:text-white transition-colors truncate">
                {displayValue}
              </a>
            ) : (
              <span className="text-sm text-white/90 font-medium">{displayValue}</span>
            )}
            <CopyButton text={displayValue} />
            {linkHref && linkHref.startsWith('http') && (
              <a href={linkHref} target="_blank" rel="noopener noreferrer"
                className="ml-0.5 p-1 rounded hover:bg-white/10 transition-colors text-white/40 hover:text-white flex-shrink-0">
                <FaExternalLinkAlt className="text-xs" />
              </a>
            )}
          </div>
        )}
        {sub && !isEmpty && <p className="text-xs text-white/40 mt-0.5">{sub}</p>}
      </div>
    </div>
  );
}

/* ══════════════════════════════════════════════ */
const ContactUs = () => {
  const [form, setForm]       = useState({ firstName:'', lastName:'', email:'', phone:'', issueType:'', message:'' });
  const [submitted, setSubmitted] = useState(false);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  const handleChange = (e) => setForm(p => ({ ...p, [e.target.name]: e.target.value }));

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true); setErrorMsg('');
    try {
      const res = await fetch(`https://formspree.io/f/${FORMSPREE_ID}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({
          firstName: form.firstName, lastName: form.lastName,
          email: form.email,        phone: form.phone || '(not provided)',
          issueType: form.issueType, message: form.message,
        }),
      });
      if (res.ok) { setSubmitted(true); }
      else { const d = await res.json(); setErrorMsg(d?.errors?.[0]?.message || 'Something went wrong.'); }
    } catch { setErrorMsg('Network error. Please check your connection.'); }
    finally { setLoading(false); }
  };

  return (
    <div className="min-h-screen bg-background">

      {/* ── Hero ── */}
      <div className="relative overflow-hidden">
        <div className="absolute inset-0 bg-gradient-to-br from-purple-500/10 via-blue-500/5 to-transparent pointer-events-none" />
        <div className="absolute -top-32 right-0 w-96 h-96 bg-purple-500/10 rounded-full blur-3xl pointer-events-none" />
        <div className="absolute top-0 -left-20 w-80 h-80 bg-blue-500/10 rounded-full blur-3xl pointer-events-none" />
        <div className="relative max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 pt-16 pb-10 text-center">
          <motion.div initial={{ opacity:0, y:-20 }} animate={{ opacity:1, y:0 }} transition={{ duration:0.6 }}>
            <div className="inline-flex items-center gap-2 px-4 py-1.5 mb-5 rounded-full bg-gradient-to-r from-purple-500/20 via-blue-500/20 to-pink-500/20 border border-purple-500/30 text-sm font-semibold">
              <FaEnvelope className="text-purple-400" />
              <span className="bg-gradient-to-r from-purple-400 via-blue-400 to-pink-400 bg-clip-text text-transparent">Get in Touch</span>
            </div>
            <h1 className="text-4xl sm:text-5xl font-bold text-foreground mb-3">Contact Us</h1>
            <p className="text-muted-foreground text-lg max-w-xl mx-auto">
              Have a question or need support? Fill in the form and we'll get back to you shortly.
            </p>
          </motion.div>
        </div>
      </div>

      {/* ── Three panels ── */}
      <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 pb-24">
        <div className="grid grid-cols-1 lg:grid-cols-5 gap-6 items-start">

          {/* ════════ LEFT — Form panel (indigo tint) ════════ */}
          <motion.div
            initial={{ opacity:0, y:24 }} animate={{ opacity:1, y:0 }} transition={{ duration:0.55, delay:0.1 }}
            className="lg:col-span-3"
          >
            <div className="rounded-2xl border border-indigo-500/20 bg-gradient-to-br from-indigo-950/60 via-slate-900/80 to-slate-900/60 backdrop-blur-sm p-6 sm:p-8 h-full">
              {submitted ? (
                <div className="flex flex-col items-center justify-center py-16 text-center space-y-4">
                  <div className="w-16 h-16 rounded-full bg-green-500/20 flex items-center justify-center">
                    <FaPaperPlane className="text-green-400 text-2xl" />
                  </div>
                  <h3 className="text-2xl font-bold text-white">Message Sent!</h3>
                  <p className="text-white/60 max-w-sm">Our team will get back to you as soon as possible.</p>
                  <button
                    onClick={() => { setSubmitted(false); setForm({ firstName:'', lastName:'', email:'', phone:'', issueType:'', message:'' }); }}
                    className="mt-2 px-5 py-2.5 text-sm font-medium rounded-xl bg-indigo-600 text-white hover:bg-indigo-500 transition-colors"
                  >
                    Send another message
                  </button>
                </div>
              ) : (
                <>
                  <h2 className="text-lg font-semibold text-white mb-6">Tell us why you want to contact us</h2>
                  <form onSubmit={handleSubmit} className="space-y-4">

                    {/* Name */}
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                      {[
                        { id:'firstName', label:'First name', placeholder:'Burak' },
                        { id:'lastName',  label:'Last name',  placeholder:'Aba'   },
                      ].map(({ id, label, placeholder }) => (
                        <div key={id} className="space-y-1.5">
                          <label className="text-xs text-white/60 font-medium" htmlFor={id}>{label}</label>
                          <input id={id} name={id} type="text" required value={form[id]} onChange={handleChange}
                            placeholder={placeholder}
                            className="w-full px-4 py-2.5 text-sm bg-white/5 border border-white/10 rounded-xl focus:outline-none focus:ring-2 focus:ring-indigo-500/50 text-white placeholder:text-white/25" />
                        </div>
                      ))}
                    </div>

                    {/* Contact */}
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                      <div className="space-y-1.5">
                        <label className="text-xs text-white/60 font-medium" htmlFor="email">Email address</label>
                        <input id="email" name="email" type="email" required value={form.email} onChange={handleChange}
                          placeholder="hello@example.com"
                          className="w-full px-4 py-2.5 text-sm bg-white/5 border border-white/10 rounded-xl focus:outline-none focus:ring-2 focus:ring-indigo-500/50 text-white placeholder:text-white/25" />
                      </div>
                      <div className="space-y-1.5">
                        <label className="text-xs text-white/60 font-medium" htmlFor="phone">
                          Phone <span className="text-white/30">(optional)</span>
                        </label>
                        <input id="phone" name="phone" type="tel" value={form.phone} onChange={handleChange}
                          placeholder="+1 234 567 8901"
                          className="w-full px-4 py-2.5 text-sm bg-white/5 border border-white/10 rounded-xl focus:outline-none focus:ring-2 focus:ring-indigo-500/50 text-white placeholder:text-white/25" />
                      </div>
                    </div>

                    {/* Issue type */}
                    <div className="space-y-1.5">
                      <label className="text-xs text-white/60 font-medium" htmlFor="issueType">Issue type</label>
                      <select id="issueType" name="issueType" required value={form.issueType} onChange={handleChange}
                        className="w-full px-4 py-2.5 text-sm bg-white/5 border border-white/10 rounded-xl focus:outline-none focus:ring-2 focus:ring-indigo-500/50 text-white appearance-none cursor-pointer">
                        <option value="" disabled className="bg-slate-900">Select a topic…</option>
                        {ISSUE_TYPES.map(t => <option key={t} value={t} className="bg-slate-900">{t}</option>)}
                      </select>
                    </div>

                    {/* Message */}
                    <div className="space-y-1.5">
                      <label className="text-xs text-white/60 font-medium" htmlFor="message">Further information about your issue</label>
                      <textarea id="message" name="message" required rows={5} value={form.message} onChange={handleChange}
                        placeholder="Please describe your issue or question in detail…"
                        className="w-full px-4 py-2.5 text-sm bg-white/5 border border-white/10 rounded-xl focus:outline-none focus:ring-2 focus:ring-indigo-500/50 text-white placeholder:text-white/25 resize-none" />
                    </div>

                    {/* Disclaimer */}
                    <p className="text-xs text-white/40 leading-relaxed border-l-2 border-white/10 pl-3">
                      To ensure the security of your data, our team may contact you to ask additional verification
                      questions, and access your account to assist with your query. For details on how we use your
                      data, please review our{' '}
                      <Link to="/privacy-policy" className="text-indigo-400 hover:underline font-medium">Privacy Policy</Link>.
                    </p>

                    {errorMsg && (
                      <p className="text-sm text-red-400 bg-red-500/10 border border-red-500/20 rounded-xl px-4 py-2.5">{errorMsg}</p>
                    )}

                    <button type="submit" disabled={loading}
                      className="w-full flex items-center justify-center gap-2 py-3 px-6 rounded-xl bg-indigo-600 text-white font-medium text-sm hover:bg-indigo-500 transition-colors disabled:opacity-60 disabled:cursor-not-allowed">
                      {loading ? (
                        <><svg className="animate-spin h-4 w-4" viewBox="0 0 24 24" fill="none">
                          <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                          <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8H4z" />
                        </svg>Sending…</>
                      ) : (
                        <><FaPaperPlane className="text-sm" /> Send Message</>
                      )}
                    </button>
                  </form>
                </>
              )}
            </div>
          </motion.div>

          {/* ════════ RIGHT — Two info panels ════════ */}
          <motion.div
            initial={{ opacity:0, x:24 }} animate={{ opacity:1, x:0 }} transition={{ duration:0.55, delay:0.2 }}
            className="lg:col-span-2 flex flex-col gap-6"
          >
            {/* Direct Contact panel (violet tint) */}
            <div className="rounded-2xl border border-violet-500/20 bg-gradient-to-br from-violet-950/60 via-slate-900/80 to-slate-900/60 backdrop-blur-sm p-6">
              <h3 className="text-base font-semibold text-white mb-1">Direct Contact</h3>
              <p className="text-xs text-white/40 mb-4">Reach us directly through these channels</p>
              <div>
                {CONTACT_INFO.map(item => (
                  <InfoRow key={item.label} {...item} />
                ))}
              </div>
            </div>

            {/* Follow Us panel (emerald tint) */}
            <div className="rounded-2xl border border-emerald-500/20 bg-gradient-to-br from-emerald-950/60 via-slate-900/80 to-slate-900/60 backdrop-blur-sm p-6">
              <h3 className="text-base font-semibold text-white mb-1">Follow Us</h3>
              <p className="text-xs text-white/40 mb-4">Stay updated on our latest news</p>
              <div>
                {SOCIAL_INFO.map(s => (
                  <InfoRow key={s.label} label={s.label} icon={s.icon} handle={s.handle} socialHref={s.href} />
                ))}
              </div>
              {/* Note */}
              <p className="mt-4 pt-4 border-t border-white/5 text-xs text-white/40 leading-relaxed">
                {CONTACT_NOTE.split(new RegExp(`(${CONTACT_NOTE_HIGHLIGHTS.join('|')})`, 'g')).map((part, i) =>
                  CONTACT_NOTE_HIGHLIGHTS.includes(part)
                    ? <span key={i} className="text-white/70 font-medium">{part}</span>
                    : part
                )}
              </p>
            </div>
          </motion.div>

        </div>
      </div>
    </div>
  );
};

export default ContactUs;
