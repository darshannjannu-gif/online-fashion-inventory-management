import React, { useState } from 'react';
import { useInventory } from '../../context/InventoryContext';
import { User, Lock, Eye, EyeOff, Loader2 } from 'lucide-react';

export const LoginView: React.FC = () => {
  const { login } = useInventory();

  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    if (isSubmitting) return;

    const cleanUser = username.trim().toLowerCase();
    const cleanPass = password;

    if (!cleanUser || !cleanPass) {
      setErrorMsg('Please enter both username and password.');
      return;
    }

    setErrorMsg(null);
    setIsSubmitting(true);

    try {
      const res = await login(cleanUser, cleanPass);
      if (!res.success) {
        const raw = res.message || '';
        if (raw.toLowerCase().includes('401') || raw.toLowerCase().includes('invalid username or password')) {
          setErrorMsg('Invalid username or password.');
        } else if (raw.toLowerCase().includes('403') || raw.toLowerCase().includes('suspended') || raw.toLowerCase().includes('inactive')) {
          setErrorMsg('Account is suspended or inactive.');
        } else if (raw.toLowerCase().includes('503') || raw.toLowerCase().includes('database')) {
          setErrorMsg('Database unavailable. Please try again later.');
        } else if (raw.toLowerCase().includes('timeout') || raw.toLowerCase().includes('aborted')) {
          setErrorMsg('Network connection timed out.');
        } else {
          setErrorMsg(raw || 'Authentication failed.');
        }
      }
    } catch (err: any) {
      const raw = err.message || '';
      if (raw.includes('Failed to fetch') || raw.includes('NetworkError')) {
        setErrorMsg('Backend unavailable. Please ensure the server is running.');
      } else if (raw.includes('timeout') || raw.includes('aborted')) {
        setErrorMsg('Network connection failed.');
      } else {
        setErrorMsg('Authentication failed.');
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#F5F5F7] flex items-center justify-center p-4 font-sans selection:bg-slate-900 selection:text-white">
      <div className="w-full max-w-sm bg-white rounded-2xl border border-slate-200/80 shadow-md p-6 sm:p-8">
        {/* Heading Section */}
        <div className="text-center mb-6">
          <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-slate-900 leading-tight">
            Welcome to the<br />Didoxx Inventory
          </h1>
          <div className="w-8 h-1 bg-indigo-600 rounded-full mx-auto mt-2.5" />
        </div>

        {/* Login Form */}
        <form onSubmit={handleLogin} className="space-y-4">
          {errorMsg && (
            <div className="p-3 rounded-xl bg-rose-50 border border-rose-200/80 text-rose-700 text-xs leading-relaxed animate-mac-fade">
              {errorMsg}
            </div>
          )}

          <div>
            <label htmlFor="username" className="block text-xs font-semibold text-slate-800 mb-1.5">
              Username
            </label>
            <div className="relative">
              <User className="w-4 h-4 absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400" />
              <input
                id="username"
                type="text"
                required
                autoFocus
                value={username}
                onChange={(e) => {
                  setUsername(e.target.value);
                  if (errorMsg) setErrorMsg(null);
                }}
                placeholder="Enter username"
                autoComplete="username"
                disabled={isSubmitting}
                className="w-full pl-10 pr-3.5 py-2.5 text-sm bg-slate-50 border border-slate-200 rounded-xl focus:bg-white focus:outline-none focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500/20 transition-all text-slate-900 placeholder:text-slate-400 disabled:opacity-60"
              />
            </div>
          </div>

          <div>
            <label htmlFor="password" className="block text-xs font-semibold text-slate-800 mb-1.5">
              Password
            </label>
            <div className="relative">
              <Lock className="w-4 h-4 absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400" />
              <input
                id="password"
                type={showPassword ? 'text' : 'password'}
                required
                value={password}
                onChange={(e) => {
                  setPassword(e.target.value);
                  if (errorMsg) setErrorMsg(null);
                }}
                placeholder="Enter password"
                autoComplete="current-password"
                disabled={isSubmitting}
                className="w-full pl-10 pr-10 py-2.5 text-sm bg-slate-50 border border-slate-200 rounded-xl focus:bg-white focus:outline-none focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500/20 transition-all text-slate-900 placeholder:text-slate-400 disabled:opacity-60"
              />
              <button
                type="button"
                onClick={() => setShowPassword((prev) => !prev)}
                className="p-1.5 absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 transition-colors cursor-pointer"
                tabIndex={-1}
                aria-label={showPassword ? 'Hide password' : 'Show password'}
              >
                {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
              </button>
            </div>
          </div>

          <button
            type="submit"
            disabled={isSubmitting || !username.trim() || !password}
            className="w-full py-2.5 px-4 bg-slate-900 hover:bg-slate-800 active:bg-slate-950 text-white font-medium text-sm rounded-xl shadow-xs transition-all disabled:opacity-50 disabled:cursor-not-allowed flex items-center justify-center gap-2 cursor-pointer pt-2.5"
          >
            {isSubmitting ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin text-indigo-300" />
                <span>Signing In...</span>
              </>
            ) : (
              <span>Sign In</span>
            )}
          </button>
        </form>
      </div>
    </div>
  );
};
