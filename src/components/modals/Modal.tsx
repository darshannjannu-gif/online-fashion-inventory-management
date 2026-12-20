import React, { useEffect, useState, useRef } from 'react';
import { createPortal } from 'react-dom';
import { X } from 'lucide-react';

export interface ModalProps {
  isOpen: boolean;
  onClose: () => void;
  title?: React.ReactNode;
  subtitle?: React.ReactNode;
  icon?: React.ReactNode;
  children: React.ReactNode;
  footer?: React.ReactNode;
  maxWidth?: string; // e.g. 'max-w-md' | 'max-w-lg' | 'max-w-xl' | 'max-w-2xl' | 'max-w-3xl' | 'max-w-4xl' | 'max-w-5xl'
  closeOnBackdropClick?: boolean;
  closeOnEscape?: boolean;
  showCloseButton?: boolean;
  formProps?: React.FormHTMLAttributes<HTMLFormElement>;
  contentClassName?: string;
  className?: string;
  containerClassName?: string;
}

export const Modal: React.FC<ModalProps> = ({
  isOpen,
  onClose,
  title,
  subtitle,
  icon,
  children,
  footer,
  maxWidth = 'max-w-lg',
  closeOnBackdropClick = true,
  closeOnEscape = true,
  showCloseButton = true,
  formProps,
  contentClassName = '',
  className = '',
  containerClassName = ''
}) => {
  const [mounted, setMounted] = useState(false);
  const modalBoxRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setMounted(true);
  }, []);

  // Lock background scroll when modal is open
  useEffect(() => {
    if (!isOpen) return;

    const originalOverflow = document.body.style.overflow;
    const originalPaddingRight = document.body.style.paddingRight;
    const scrollBarWidth = window.innerWidth - document.documentElement.clientWidth;

    document.body.style.overflow = 'hidden';
    if (scrollBarWidth > 0) {
      document.body.style.paddingRight = `${scrollBarWidth}px`;
    }

    return () => {
      document.body.style.overflow = originalOverflow;
      document.body.style.paddingRight = originalPaddingRight;
    };
  }, [isOpen]);

  // Handle Escape key to close
  useEffect(() => {
    if (!isOpen || !closeOnEscape) return;

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.stopPropagation();
        onClose();
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, closeOnEscape, onClose]);

  if (!mounted || !isOpen) return null;

  const handleBackdropClick = (e: React.MouseEvent<HTMLDivElement>) => {
    if (e.target === e.currentTarget && closeOnBackdropClick) {
      onClose();
    }
  };

  const hasHeader = Boolean(title || showCloseButton);

  const innerContent = (
    <>
      {/* Pinned Header */}
      {hasHeader && (
        <div className="flex-shrink-0 px-6 py-4 border-b border-slate-100 flex items-center justify-between bg-slate-50/80">
          <div className="min-w-0 pr-4">
            {title && (
              <h3 className="text-base font-semibold text-slate-900 flex items-center gap-2 truncate">
                {icon && <span className="flex-shrink-0">{icon}</span>}
                <span className="truncate">{title}</span>
              </h3>
            )}
            {subtitle && (
              <p className="text-xs text-slate-500 mt-0.5 leading-relaxed line-clamp-2">
                {subtitle}
              </p>
            )}
          </div>
          {showCloseButton && (
            <button
              type="button"
              onClick={onClose}
              className="flex-shrink-0 p-1.5 rounded-full text-slate-400 hover:text-slate-700 hover:bg-slate-200/60 transition-colors cursor-pointer"
              aria-label="Close dialog"
            >
              <X className="w-4 h-4" />
            </button>
          )}
        </div>
      )}

      {/* Scrollable Body */}
      <div className={`flex-1 overflow-y-auto ${contentClassName || 'p-6 space-y-4'}`}>
        {children}
      </div>

      {/* Pinned Footer */}
      {footer && (
        <div className="flex-shrink-0 px-6 py-4 border-t border-slate-100 flex items-center justify-end gap-2.5 bg-slate-50/50">
          {footer}
        </div>
      )}
    </>
  );

  const modalElement = (
    <div
      className={`fixed inset-0 z-[9999] flex items-center justify-center p-3 sm:p-4 md:p-6 bg-black/50 backdrop-blur-sm overflow-y-auto animate-modal-backdrop ${containerClassName}`}
      onClick={handleBackdropClick}
      role="dialog"
      aria-modal="true"
    >
      <div
        ref={modalBoxRef}
        onClick={(e) => e.stopPropagation()}
        className={`relative w-full ${maxWidth} max-h-[90dvh] flex flex-col bg-white rounded-2xl sm:rounded-3xl shadow-2xl border border-slate-200/80 overflow-hidden my-auto text-left animate-modal-pop ${className}`}
      >
        {formProps ? (
          <form {...formProps} className="flex flex-col flex-1 min-h-0 overflow-hidden">
            {innerContent}
          </form>
        ) : (
          innerContent
        )}
      </div>
    </div>
  );

  return createPortal(modalElement, document.body);
};

// Sub-components for flexible composition
export const ModalHeader: React.FC<{
  title: React.ReactNode;
  subtitle?: React.ReactNode;
  icon?: React.ReactNode;
  onClose?: () => void;
  className?: string;
}> = ({ title, subtitle, icon, onClose, className = '' }) => (
  <div className={`flex-shrink-0 px-6 py-4 border-b border-slate-100 flex items-center justify-between bg-slate-50/80 ${className}`}>
    <div className="min-w-0 pr-4">
      <h3 className="text-base font-semibold text-slate-900 flex items-center gap-2 truncate">
        {icon && <span className="flex-shrink-0">{icon}</span>}
        <span className="truncate">{title}</span>
      </h3>
      {subtitle && (
        <p className="text-xs text-slate-500 mt-0.5 leading-relaxed line-clamp-2">
          {subtitle}
        </p>
      )}
    </div>
    {onClose && (
      <button
        type="button"
        onClick={onClose}
        className="flex-shrink-0 p-1.5 rounded-full text-slate-400 hover:text-slate-700 hover:bg-slate-200/60 transition-colors cursor-pointer"
        aria-label="Close dialog"
      >
        <X className="w-4 h-4" />
      </button>
    )}
  </div>
);

export const ModalBody: React.FC<{
  children: React.ReactNode;
  className?: string;
}> = ({ children, className = '' }) => (
  <div className={`flex-1 overflow-y-auto p-6 space-y-4 ${className}`}>
    {children}
  </div>
);

export const ModalFooter: React.FC<{
  children: React.ReactNode;
  className?: string;
}> = ({ children, className = '' }) => (
  <div className={`flex-shrink-0 px-6 py-4 border-t border-slate-100 flex items-center justify-end gap-2.5 bg-slate-50/50 ${className}`}>
    {children}
  </div>
);
