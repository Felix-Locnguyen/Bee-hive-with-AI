import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Icon } from './Icons';
import { CreateHiveSheet } from './CreateHiveSheet';
import { useApp } from '../context/AppContext';

const BTN_SIZE = 56;
const MARGIN = 14;
const DRAG_THRESHOLD = 7;
const IDLE_MS = 3500;

function clamp(val, min, max) {
  return Math.min(Math.max(val, min), max);
}

export function AssistiveButton() {
  const { openSheet, closeSheet } = useApp();
  const [menuOpen, setMenuOpen] = useState(false);
  const [idle, setIdle] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [pos, setPos] = useState(() => ({
    x: typeof window !== 'undefined' ? window.innerWidth - BTN_SIZE - MARGIN : 300,
    y: typeof window !== 'undefined' ? Math.round(window.innerHeight * 0.68) : 480,
  }));

  const dragRef = useRef({
    active: false,
    moved: false,
    startX: 0,
    startY: 0,
    origX: 0,
    origY: 0,
  });
  const idleTimerRef = useRef(null);

  const resetIdleTimer = useCallback(() => {
    setIdle(false);
    if (idleTimerRef.current) clearTimeout(idleTimerRef.current);
    if (!menuOpen && !dragging) {
      idleTimerRef.current = setTimeout(() => setIdle(true), IDLE_MS);
    }
  }, [menuOpen, dragging]);

  useEffect(() => {
    resetIdleTimer();
    return () => {
      if (idleTimerRef.current) clearTimeout(idleTimerRef.current);
    };
  }, [resetIdleTimer]);

  useEffect(() => {
    const onResize = () => {
      setPos((p) => {
        const maxX = window.innerWidth - BTN_SIZE - MARGIN;
        const maxY = window.innerHeight - BTN_SIZE - MARGIN;
        const snapRight = p.x + BTN_SIZE / 2 > window.innerWidth / 2;
        return {
          x: snapRight ? maxX : MARGIN,
          y: clamp(p.y, MARGIN, maxY),
        };
      });
    };
    window.addEventListener('resize', onResize);
    return () => window.removeEventListener('resize', onResize);
  }, []);

  const onPointerDown = (e) => {
    resetIdleTimer();
    e.currentTarget.setPointerCapture?.(e.pointerId);
    dragRef.current = {
      active: true,
      moved: false,
      startX: e.clientX,
      startY: e.clientY,
      origX: pos.x,
      origY: pos.y,
    };
    setDragging(true);
  };

  const onPointerMove = (e) => {
    if (!dragRef.current.active) return;
    const dx = e.clientX - dragRef.current.startX;
    const dy = e.clientY - dragRef.current.startY;
    if (Math.hypot(dx, dy) > DRAG_THRESHOLD) {
      dragRef.current.moved = true;
    }
    const maxX = window.innerWidth - BTN_SIZE - MARGIN;
    const maxY = window.innerHeight - BTN_SIZE - MARGIN;
    setPos({
      x: clamp(dragRef.current.origX + dx, MARGIN, maxX),
      y: clamp(dragRef.current.origY + dy, MARGIN, maxY),
    });
  };

  const onPointerUp = () => {
    if (!dragRef.current.active) return;
    const wasMoved = dragRef.current.moved;
    dragRef.current.active = false;
    dragRef.current.moved = false;
    setDragging(false);

    if (wasMoved) {
      const maxX = window.innerWidth - BTN_SIZE - MARGIN;
      const snapRight = pos.x + BTN_SIZE / 2 > window.innerWidth / 2;
      setPos((p) => ({
        ...p,
        x: snapRight ? maxX : MARGIN,
      }));
    } else {
      setMenuOpen((prev) => !prev);
    }
    resetIdleTimer();
  };

  const handleOpenCreateHive = () => {
    setMenuOpen(false);
    openSheet(<CreateHiveSheet onClose={closeSheet} />);
  };

  const menuOnLeft = typeof window !== 'undefined' && pos.x + BTN_SIZE / 2 > window.innerWidth / 2;

  return (
    <>
      <div
        className={`assistive-backdrop ${menuOpen ? 'show' : ''}`}
        aria-hidden="true"
        onClick={() => setMenuOpen(false)}
      />
      <div
        className={`assistive-wrap ${dragging ? 'dragging' : 'snapping'} ${idle && !menuOpen ? 'idle' : ''}`}
        style={{ transform: `translate3d(${pos.x}px, ${pos.y}px, 0)` }}
        onMouseEnter={resetIdleTimer}
        onFocus={resetIdleTimer}
      >
        <div
          className={`assistive-menu ${menuOnLeft ? 'align-right' : 'align-left'} ${menuOpen ? 'open' : ''}`}
          role="menu"
          aria-label="Menu trợ năng"
          aria-hidden={!menuOpen}
        >
          <button
            type="button"
            className="assistive-item"
            role="menuitem"
            tabIndex={menuOpen ? 0 : -1}
            onClick={handleOpenCreateHive}
          >
            <Icon name="hex" size={18} />
            <span>Tạo thùng ong mới</span>
          </button>
          <button
            type="button"
            className="assistive-item muted"
            role="menuitem"
            tabIndex={menuOpen ? 0 : -1}
            onClick={() => setMenuOpen(false)}
          >
            <Icon name="close" size={18} />
            <span>Đóng</span>
          </button>
        </div>

        <button
          type="button"
          className={`assistive-btn ${menuOpen ? 'open' : ''}`}
          aria-label="Nút trợ năng"
          aria-expanded={menuOpen}
          onPointerDown={onPointerDown}
          onPointerMove={onPointerMove}
          onPointerUp={onPointerUp}
          onPointerCancel={onPointerUp}
        >
          <span className="assistive-ring outer" />
          <span className="assistive-ring mid" />
          <span className="assistive-ring inner" />
        </button>
      </div>
    </>
  );
}
