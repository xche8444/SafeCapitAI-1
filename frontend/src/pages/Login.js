import React, { useState } from 'react';
import { motion } from 'framer-motion';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import {
  AlertCircle,
  ArrowRight,
  Eye,
  EyeOff,
  KeyRound,
  Lock,
  Mail,
  ShieldCheck,
  Sparkles,
  UserCog,
} from 'lucide-react';
import logoCombo from '../picture/safecapitai-logo-combo-transparent.png';
import { useAuth } from '../context/AuthContext';
import { apiService } from '../services/api';

const Login = () => {
  const [formData, setFormData] = useState({
    email: '',
    password: '',
  });
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [otpLoading, setOtpLoading] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [otpCode, setOtpCode] = useState('');
  const [devOtp, setDevOtp] = useState('');
  const [loginMode, setLoginMode] = useState('password');
  const [isAdminLogin, setIsAdminLogin] = useState(false);
  const [fieldErrors, setFieldErrors] = useState({});
  const [touched, setTouched] = useState({});

  const { login, sendOtp, verifyOtpLogin, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const redirectTarget = location.state?.from?.pathname
    ? `${location.state.from.pathname}${location.state.from.search || ''}${location.state.from.hash || ''}`
    : null;

  const emailRegex = /^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$/;

  const validateForm = () => {
    const errors = {};
    if (!formData.email.trim()) errors.email = "Email can't be empty";
    else if (!emailRegex.test(formData.email)) errors.email = 'Invalid email address';
    if (loginMode === 'password' && !formData.password) errors.password = "Password can't be empty";
    return errors;
  };

  const canSubmitPassword = formData.email.trim() && formData.password;

  const handleChange = (e) => {
    if (e.target.name === 'email') {
      setOtpCode('');
      setDevOtp('');
    }
    setFormData({
      ...formData,
      [e.target.name]: e.target.value,
    });
    setError('');
    setSuccess('');
    setFieldErrors({ ...fieldErrors, [e.target.name]: '' });
  };

  const handleBlur = (e) => {
    setTouched({ ...touched, [e.target.name]: true });
    setFieldErrors(validateForm());
  };

  function stripStatusCodePrefix(msg) {
    return typeof msg === 'string' ? msg.replace(/^[0-9]{3}:\s*/, '') : msg;
  }

  const resolveCurrentRole = async (candidateRole) => {
    const direct = String(candidateRole || '').toLowerCase();
    if (direct) return direct;
    try {
      const username = localStorage.getItem('cryptoai_username');
      const token =
        localStorage.getItem('cryptoai_access_token') ||
        localStorage.getItem('access_token');
      if (!username || !token) return '';
      const me = await apiService.getCurrentUser(username, token);
      return String(me?.role || '').toLowerCase();
    } catch (_) {
      return '';
    }
  };

  const hasAdminAccess = async () => {
    try {
      const token =
        localStorage.getItem('cryptoai_access_token') ||
        localStorage.getItem('access_token');
      if (!token) return false;
      await apiService.makeRequest('/admin/users?limit=1&offset=0', {
        method: 'GET',
        headers: {
          Authorization: `Bearer ${token}`,
        },
      });
      return true;
    } catch (_) {
      return false;
    }
  };

  const completeLogin = async (result, adminMessage = 'Admin login successful.') => {
    const role = await resolveCurrentRole(result.role);
    if (isAdminLogin) {
      const isAdmin = role === 'admin' || (await hasAdminAccess());
      if (!isAdmin) {
        await logout();
        setError('This account is not an admin account.');
        return;
      }
      setSuccess(adminMessage);
      setTimeout(() => navigate('/admin'), 500);
      return;
    }

    setSuccess(result.message || 'Signed in successfully.');
    setTimeout(() => {
      if (result.hasPreferences === false) {
        navigate('/preferences');
      } else if (redirectTarget && redirectTarget !== '/login') {
        navigate(redirectTarget, { replace: true });
      } else {
        navigate('/dashboard-redesign');
      }
    }, 800);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSuccess('');
    const errors = validateForm();
    setFieldErrors(errors);
    setTouched({ email: true, password: true });
    if (Object.keys(errors).length > 0) return;
    setLoading(true);
    try {
      const result = await login(formData.email, formData.password, '');
      if (result.success) {
        await completeLogin(result);
      } else {
        setError(stripStatusCodePrefix(result.message));
      }
    } catch (err) {
      setError(stripStatusCodePrefix(err.message || 'An error occurred during login. Please try again.'));
    } finally {
      setLoading(false);
    }
  };

  const handleSendCode = async () => {
    setError('');
    setSuccess('');
    setDevOtp('');
    if (!formData.email.trim() || !emailRegex.test(formData.email)) {
      setError('Please enter a valid email address.');
      return;
    }
    setOtpLoading(true);
    try {
      const result = await sendOtp(formData.email);
      if (result.success) {
        if (result.dev_otp) {
          setDevOtp(result.dev_otp);
          setSuccess('OTP dev mode is enabled. Use the code shown below to sign in.');
        } else {
          setSuccess(result.message || 'OTP sent.');
        }
      } else {
        setError(stripStatusCodePrefix(result.message));
      }
    } catch (err) {
      const msg = stripStatusCodePrefix(err.message || 'Failed to send OTP.');
      if (msg.includes('Email delivery unavailable')) {
        setError('Email delivery unavailable. Try password login or enable OTP_DEV_MODE.');
      } else {
        setError(msg);
      }
    } finally {
      setOtpLoading(false);
    }
  };

  const handleVerifyOtp = async () => {
    setError('');
    setSuccess('');
    if (!formData.email.trim() || !emailRegex.test(formData.email)) {
      setError('Please enter a valid email address.');
      return;
    }
    if (!otpCode.trim()) {
      setError('Please enter the OTP code.');
      return;
    }
    setOtpLoading(true);
    try {
      const result = await verifyOtpLogin(formData.email, otpCode.trim());
      if (result.success) {
        await completeLogin(result);
      } else {
        setError(stripStatusCodePrefix(result.message));
      }
    } catch (err) {
      setError(stripStatusCodePrefix(err.message || 'OTP login failed.'));
    } finally {
      setOtpLoading(false);
    }
  };

  const toggleAdminLogin = () => {
    setIsAdminLogin((prev) => !prev);
    setError('');
    setSuccess('');
  };

  return (
    <main className="relative min-h-screen overflow-hidden bg-[#05070a] pt-[4.25rem] text-slate-100">
      <div className="absolute inset-0 bg-[linear-gradient(rgba(148,163,184,0.08)_1px,transparent_1px),linear-gradient(90deg,rgba(148,163,184,0.07)_1px,transparent_1px)] bg-[size:56px_56px]" />
      <div className="absolute inset-0 bg-[radial-gradient(circle_at_22%_18%,rgba(45,212,191,0.18),transparent_31%),radial-gradient(circle_at_82%_12%,rgba(245,158,11,0.12),transparent_28%),linear-gradient(180deg,rgba(5,7,10,0.3),#05070a_82%)]" />

      <section className="relative mx-auto grid min-h-[calc(100vh-4.25rem)] w-full max-w-6xl grid-cols-1 items-start gap-10 px-5 py-8 lg:grid-cols-[1.05fr_0.95fr] lg:px-8 lg:pb-10 lg:pt-[12vh]">
        <motion.div
          className="hidden lg:block"
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.55 }}
        >
          <div className="mb-10">
            <img
              src={logoCombo}
              alt="SafeCapitAI"
              className="h-[4.5rem] w-auto max-w-[230px] object-contain drop-shadow-[0_0_12px_rgba(45,212,191,0.25)]"
            />
            <p className="mt-3 text-sm font-semibold text-slate-400">Risk intelligence workspace</p>
          </div>

          <h1 className="max-w-xl text-5xl font-black leading-[0.96] tracking-normal text-white xl:text-6xl">
            Sign in to a quieter market command center.
          </h1>
          <p className="mt-6 max-w-lg text-base leading-7 text-slate-400">
            Continue into portfolio diagnostics, message intelligence, policy radar, and AI-assisted risk review.
          </p>

          <div className="mt-10 grid max-w-xl grid-cols-3 gap-3">
            {[
              ['24h', 'signal memory'],
              ['3', 'risk lenses'],
              ['1', 'clean sign-in'],
            ].map(([value, label]) => (
              <div key={label} className="rounded-xl border border-white/10 bg-white/[0.035] p-4">
                <strong className="block text-2xl font-black text-white">{value}</strong>
                <span className="mt-1 block text-xs font-bold uppercase text-slate-500">{label}</span>
              </div>
            ))}
          </div>
        </motion.div>

        <motion.div
          className="mx-auto w-full max-w-[450px]"
          initial={{ opacity: 0, y: 24 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.55, delay: 0.08 }}
        >
          <div className="rounded-2xl border border-white/12 bg-[#0a0f16]/92 p-5 shadow-[0_32px_90px_rgba(0,0,0,0.48)] backdrop-blur-2xl sm:p-6">
            <div className="mb-7 flex items-start justify-between gap-4">
              <div>
                <div className="mb-4 lg:hidden">
                  <img
                    src={logoCombo}
                    alt="SafeCapitAI"
                    className="h-12 w-auto max-w-[175px] object-contain"
                  />
                </div>
                <p className="inline-flex items-center gap-2 rounded-full border border-teal-300/20 bg-teal-300/8 px-3 py-1 text-xs font-bold uppercase text-teal-200">
                  {isAdminLogin ? <UserCog className="h-3.5 w-3.5" /> : <ShieldCheck className="h-3.5 w-3.5" />}
                  {isAdminLogin ? 'Admin access' : 'Secure access'}
                </p>
                <h2 className="mt-4 text-3xl font-black tracking-normal text-white">
                  {isAdminLogin ? 'Admin sign in' : 'Welcome back'}
                </h2>
                <p className="mt-2 text-sm leading-6 text-slate-400">
                  {isAdminLogin
                    ? 'Use an administrator account to continue.'
                    : 'Enter your credentials or request a one-time email code.'}
                </p>
              </div>
              <button
                type="button"
                onClick={toggleAdminLogin}
                className="rounded-lg border border-white/10 bg-white/[0.04] p-2 text-slate-400 transition hover:border-teal-300/35 hover:text-teal-200"
                aria-label="Toggle admin login"
              >
                <UserCog className="h-4 w-4" />
              </button>
            </div>

            <form onSubmit={handleSubmit} className="space-y-5">
              {error && (
                <motion.div
                  className="flex items-start gap-2 rounded-lg border border-red-400/25 bg-red-500/10 p-3 text-sm text-red-200"
                  initial={{ opacity: 0, y: -8 }}
                  animate={{ opacity: 1, y: 0 }}
                >
                  <AlertCircle className="mt-0.5 h-4 w-4 flex-shrink-0" />
                  <span>{error}</span>
                </motion.div>
              )}

              {success && (
                <motion.div
                  className="flex items-start gap-2 rounded-lg border border-teal-300/25 bg-teal-300/10 p-3 text-sm text-teal-100"
                  initial={{ opacity: 0, y: -8 }}
                  animate={{ opacity: 1, y: 0 }}
                >
                  <Sparkles className="mt-0.5 h-4 w-4 flex-shrink-0" />
                  <span>{success}</span>
                </motion.div>
              )}

              <div className="grid grid-cols-2 rounded-xl border border-white/10 bg-black/20 p-1">
                <button
                  type="button"
                  onClick={() => {
                    setLoginMode('password');
                    setError('');
                    setSuccess('');
                  }}
                  className={`h-10 rounded-lg text-sm font-bold transition ${
                    loginMode === 'password'
                      ? 'bg-white text-slate-950'
                      : 'text-slate-400 hover:text-white'
                  }`}
                >
                  Password
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setLoginMode('otp');
                    setError('');
                    setSuccess('');
                  }}
                  className={`h-10 rounded-lg text-sm font-bold transition ${
                    loginMode === 'otp'
                      ? 'bg-white text-slate-950'
                      : 'text-slate-400 hover:text-white'
                  }`}
                >
                  Email code
                </button>
              </div>

              <div className="space-y-2">
                <label className="text-xs font-bold uppercase text-slate-500" htmlFor="login-email">
                  Email
                </label>
                <div className="relative">
                  <Mail className="absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
                  <input
                    id="login-email"
                    name="email"
                    type="email"
                    placeholder="you@example.com"
                    value={formData.email}
                    onChange={handleChange}
                    onBlur={handleBlur}
                    className="h-12 w-full rounded-lg border border-white/10 bg-white/[0.045] pl-10 pr-4 text-sm font-semibold text-white outline-none transition placeholder:text-slate-600 focus:border-teal-300/50 focus:bg-white/[0.07] focus:ring-4 focus:ring-teal-300/10"
                  />
                </div>
                {touched.email && fieldErrors.email && (
                  <p className="flex items-center gap-1 text-xs font-semibold text-red-300">
                    <AlertCircle className="h-3 w-3" />
                    {fieldErrors.email}
                  </p>
                )}
              </div>

              {loginMode === 'password' ? (
                <div className="space-y-2">
                  <label className="text-xs font-bold uppercase text-slate-500" htmlFor="login-password">
                    Password
                  </label>
                  <div className="relative">
                    <Lock className="absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
                    <input
                      id="login-password"
                      type={showPassword ? 'text' : 'password'}
                      name="password"
                      placeholder="Your password"
                      value={formData.password}
                      onChange={handleChange}
                      onBlur={handleBlur}
                      className="h-12 w-full rounded-lg border border-white/10 bg-white/[0.045] pl-10 pr-11 text-sm font-semibold text-white outline-none transition placeholder:text-slate-600 focus:border-teal-300/50 focus:bg-white/[0.07] focus:ring-4 focus:ring-teal-300/10"
                    />
                    <button
                      type="button"
                      className="absolute right-3.5 top-1/2 -translate-y-1/2 text-slate-500 transition hover:text-teal-200"
                      onClick={() => setShowPassword(!showPassword)}
                      aria-label={showPassword ? 'Hide password' : 'Show password'}
                    >
                      {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                    </button>
                  </div>
                  {touched.password && fieldErrors.password && (
                    <p className="flex items-center gap-1 text-xs font-semibold text-red-300">
                      <AlertCircle className="h-3 w-3" />
                      {fieldErrors.password}
                    </p>
                  )}
                </div>
              ) : (
                <div className="space-y-3 rounded-xl border border-white/10 bg-white/[0.03] p-3">
                  <div className="flex gap-2">
                    <button
                      type="button"
                      onClick={handleSendCode}
                      className="h-11 flex-1 rounded-lg border border-white/10 bg-white/[0.05] text-sm font-bold text-white transition hover:border-teal-300/35 disabled:cursor-not-allowed disabled:opacity-50"
                      disabled={otpLoading || !formData.email.trim()}
                    >
                      {otpLoading ? 'Sending...' : 'Send code'}
                    </button>
                    <div className="relative w-36">
                      <KeyRound className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
                      <input
                        name="otp"
                        placeholder="Code"
                        value={otpCode}
                        onChange={(e) => setOtpCode(e.target.value)}
                        className="h-11 w-full rounded-lg border border-white/10 bg-black/20 pl-9 pr-3 text-sm font-bold text-white outline-none transition placeholder:text-slate-600 focus:border-teal-300/50 focus:ring-4 focus:ring-teal-300/10"
                      />
                    </div>
                  </div>
                  {devOtp && (
                    <div className="rounded-lg border border-amber-300/25 bg-amber-300/10 px-3 py-2 text-xs text-amber-100">
                      Dev OTP: <span className="font-mono font-bold text-white">{devOtp}</span>
                    </div>
                  )}
                  <button
                    type="button"
                    onClick={handleVerifyOtp}
                    className="group flex h-12 w-full items-center justify-center gap-2 rounded-lg bg-gradient-to-r from-teal-300 to-amber-300 text-sm font-black text-slate-950 transition hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-50"
                    disabled={otpLoading || !formData.email.trim() || !otpCode.trim()}
                  >
                    {otpLoading ? 'Verifying...' : 'Verify and enter'}
                    <ArrowRight className="h-4 w-4 transition group-hover:translate-x-0.5" />
                  </button>
                </div>
              )}

              {loginMode === 'password' && (
                <button
                  type="submit"
                  className="group flex h-12 w-full items-center justify-center gap-2 rounded-lg bg-gradient-to-r from-teal-300 to-amber-300 text-sm font-black text-slate-950 transition hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-50"
                  disabled={loading || !canSubmitPassword}
                >
                  {loading ? 'Signing in...' : isAdminLogin ? 'Enter admin console' : 'Enter workspace'}
                  <ArrowRight className="h-4 w-4 transition group-hover:translate-x-0.5" />
                </button>
              )}
            </form>

            <div className="mt-6 flex items-center justify-between border-t border-white/10 pt-5 text-sm">
              <span className="text-slate-500">New to SafeCapitAI?</span>
              <Link to="/signup" className="font-bold text-teal-200 transition hover:text-white">
                Create account
              </Link>
            </div>
          </div>
        </motion.div>
      </section>
    </main>
  );
};

export default Login;
