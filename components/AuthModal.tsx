import React, { useState } from 'react';
import { authService } from '../services/authService';
import { X } from 'lucide-react';

interface AuthModalProps {
    isOpen: boolean;
    onClose: () => void;
    onSuccess: (username: string) => void;
}

const AuthModal: React.FC<AuthModalProps> = ({ isOpen, onClose, onSuccess }) => {
    const [isLogin, setIsLogin] = useState(true);
    const [username, setUsername] = useState('');
    const [email, setEmail] = useState('');
    const [password, setPassword] = useState('');
    const [adminSecret, setAdminSecret] = useState('');
    const [error, setError] = useState('');
    const [loading, setLoading] = useState(false);

    if (!isOpen) return null;

    const handleSubmit = async (e: React.FormEvent) => {
        e.preventDefault();
        setError('');
        setLoading(true);

        try {
            if (isLogin) {
                await authService.login(username, password);
                onSuccess(username);
            } else {
                await authService.register(username, email, password, adminSecret);
                // Automatically login after registration
                await authService.login(username, password);
                onSuccess(username);
            }
            onClose();
        } catch (err: any) {
            setError(err.message || 'Authentication failed');
        } finally {
            setLoading(false);
        }
    };

    return (
        <div className="fixed inset-0 z-[100] flex items-center justify-center bg-black/80 backdrop-blur-sm p-4">
            <div className="baroque-panel max-w-md w-full p-8 md:p-12 relative animate-in fade-in zoom-in duration-300">
                <button
                    onClick={onClose}
                    className="absolute top-4 right-4 text-pink-500/50 hover:text-pink-500 transition-colors"
                >
                    <X size={24} />
                </button>

                <h2 className="text-3xl font-baroque text-pink-500 text-center uppercase tracking-widest mb-8 pink-glow">
                    {isLogin ? 'Вход в Систему' : 'Регистрация'}
                </h2>

                <form onSubmit={handleSubmit} className="space-y-6">
                    <div className="space-y-1">
                        <label className="text-[10px] font-black uppercase tracking-[0.2em] text-pink-500/60">Логин</label>
                        <input
                            type="text"
                            value={username}
                            onChange={(e) => setUsername(e.target.value)}
                            required
                            className="w-full bg-black/50 border border-pink-500/20 p-3 text-white focus:outline-none focus:border-pink-500 transition-colors font-serif italic"
                        />
                    </div>

                    {!isLogin && (
                        <div className="space-y-1">
                            <label className="text-[10px] font-black uppercase tracking-[0.2em] text-pink-500/60">Email</label>
                            <input
                                type="email"
                                value={email}
                                onChange={(e) => setEmail(e.target.value)}
                                required
                                className="w-full bg-black/50 border border-pink-500/20 p-3 text-white focus:outline-none focus:border-pink-500 transition-colors font-serif italic"
                            />
                        </div>
                    )}

                    <div className="space-y-1">
                        <label className="text-[10px] font-black uppercase tracking-[0.2em] text-pink-500/60">Пароль</label>
                        <input
                            type="password"
                            value={password}
                            onChange={(e) => setPassword(e.target.value)}
                            required
                            className="w-full bg-black/50 border border-pink-500/20 p-3 text-white focus:outline-none focus:border-pink-500 transition-colors font-serif italic"
                        />
                    </div>

                    {!isLogin && (
                        <div className="space-y-1">
                            <label className="text-[10px] font-black uppercase tracking-[0.2em] text-pink-500/60">Admin Secret (Необязательно)</label>
                            <input
                                type="password"
                                value={adminSecret}
                                onChange={(e) => setAdminSecret(e.target.value)}
                                className="w-full bg-black/50 border border-pink-500/20 p-3 text-white focus:outline-none focus:border-pink-500 transition-colors font-serif italic"
                            />
                        </div>
                    )}

                    {error && (
                        <div className="text-red-500 text-[10px] uppercase font-bold tracking-wider text-center bg-red-500/10 p-2 border border-red-500/20">
                            {error}
                        </div>
                    )}

                    <button
                        type="submit"
                        disabled={loading}
                        className="w-full py-4 bg-[#ff2d75] text-black font-baroque font-black text-xs uppercase tracking-[0.3em] hover:bg-white transition-all shadow-[0_0_20px_rgba(255,45,117,0.3)] disabled:opacity-50"
                    >
                        {loading ? 'Обработка...' : (isLogin ? 'Войти' : 'Создать Аккаунт')}
                    </button>
                </form>

                <div className="mt-8 text-center">
                    <button
                        onClick={() => setIsLogin(!isLogin)}
                        className="text-pink-500/60 hover:text-pink-500 text-[10px] uppercase tracking-widest transition-colors font-bold"
                    >
                        {isLogin ? 'У вас нет аккаунта? Зарегистрироваться' : 'Уже есть аккаунт? Войти'}
                    </button>
                </div>

            </div>
        </div>
    );
};

export default AuthModal;
