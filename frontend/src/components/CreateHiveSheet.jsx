import React, { useEffect, useRef, useState } from 'react';
import QRCode from 'qrcode';
import { Icon } from './Icons';
import { ZONES, BREEDS } from '../services/mockData';
import { api } from '../services/api';
import { useApp } from '../context/AppContext';

const NEW_ZONE_VALUE = '__new__';

export function CreateHiveSheet({ onClose }) {
  const { showToast } = useApp();
  const [availableZones, setAvailableZones] = useState(ZONES);
  const [zoneChoice, setZoneChoice] = useState(ZONES[0] || 'A');
  const [customZone, setCustomZone] = useState('');
  const [colonyAge, setColonyAge] = useState('');
  const [breed, setBreed] = useState(BREEDS[0] || 'Ong nội');
  const [qrGeneratedAt, setQrGeneratedAt] = useState('');
  const [qrPayload, setQrPayload] = useState('');
  const [err, setErr] = useState('');
  const [saving, setSaving] = useState(false);

  const qrCanvasRef = useRef(null);

  useEffect(() => {
    api.getHives()
      .then((data) => {
        if (Array.isArray(data) && data.length > 0) {
          const merged = Array.from(new Set([...ZONES, ...data.map((h) => h.zone).filter(Boolean)]));
          setAvailableZones(merged);
        }
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (qrPayload && qrCanvasRef.current) {
      QRCode.toCanvas(qrCanvasRef.current, qrPayload, { width: 120, margin: 1 }, () => {});
    }
  }, [qrPayload]);

  const resolvedZone = zoneChoice === NEW_ZONE_VALUE ? customZone.trim() : zoneChoice;

  const handleGenerateQr = () => {
    if (!resolvedZone) {
      setErr('Vui lòng chọn hoặc nhập tên khu vực mới trước khi tạo mã QR.');
      return;
    }
    const ts = new Date().toISOString();
    setQrGeneratedAt(ts);
    setQrPayload(`vietbee://hive/pending?zone=${encodeURIComponent(resolvedZone)}&t=${encodeURIComponent(ts)}`);
    setErr('');
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!resolvedZone) {
      setErr('Vui lòng chọn hoặc nhập tên khu vực.');
      return;
    }
    const ageNum = parseInt(colonyAge, 10);
    if (Number.isNaN(ageNum) || ageNum < 0) {
      setErr('Vui lòng nhập tuổi đàn hợp lệ (số tháng >= 0).');
      return;
    }
    if (!breed) {
      setErr('Vui lòng chọn giống ong.');
      return;
    }
    if (!qrGeneratedAt) {
      setErr('Vui lòng nhấn "Tạo mã QR" để ghi nhận thời điểm tạo thùng.');
      return;
    }

    setSaving(true);
    setErr('');
    try {
      const created = await api.createHive({
        farm_id: 1,
        zone: resolvedZone,
        breed,
        colony_age_months: ageNum,
        honey_yield: 0,
        qr_generated_at: qrGeneratedAt,
        status: 'ok',
      });
      window.dispatchEvent(new CustomEvent('vietbee:hive-created', { detail: created }));
      showToast(`Đã tạo thùng ${created.code} (Khu ${created.zone})`);
      onClose();
    } catch (error) {
      setErr(error.message || 'Không thể tạo thùng ong mới.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <form onSubmit={handleSubmit}>
      <div className="hd">
        <h3>Tạo thùng ong mới</h3>
        <button type="button" className="ibtn" onClick={onClose} aria-label="Đóng">
          <Icon name="close" size={20} />
        </button>
      </div>

      <div className="hint" style={{ marginTop: 6 }}>
        Mã thùng tự động cấp · Sản lượng mật mặc định: <b>0 kg</b>
      </div>

      <div className="fld" style={{ marginTop: 12 }}>
        <label htmlFor="nh-zone">Khu vực *</label>
        <select
          id="nh-zone"
          value={zoneChoice}
          onChange={(e) => setZoneChoice(e.target.value)}
        >
          {availableZones.map((z) => (
            <option key={z} value={z}>
              Khu {z}
            </option>
          ))}
          <option value={NEW_ZONE_VALUE}>+ Khu vực mới...</option>
        </select>
      </div>

      {zoneChoice === NEW_ZONE_VALUE && (
        <div className="fld">
          <label htmlFor="nh-custom-zone">Tên khu vực mới *</label>
          <input
            id="nh-custom-zone"
            type="text"
            placeholder="Ví dụ: E hoặc Vườn sau"
            value={customZone}
            onChange={(e) => setCustomZone(e.target.value)}
            maxLength={40}
          />
        </div>
      )}

      <div className="two">
        <div className="fld">
          <label htmlFor="nh-age">Tuổi đàn (tháng) *</label>
          <input
            id="nh-age"
            type="number"
            min="0"
            max="240"
            placeholder="Ví dụ: 6"
            value={colonyAge}
            onChange={(e) => setColonyAge(e.target.value)}
          />
        </div>
        <div className="fld">
          <label htmlFor="nh-breed">Giống ong *</label>
          <select
            id="nh-breed"
            value={breed}
            onChange={(e) => setBreed(e.target.value)}
          >
            {BREEDS.map((b) => (
              <option key={b} value={b}>
                {b}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="fld">
        <label>Mã QR &amp; Ngày tạo (tự động ghi nhận)</label>
        <div style={{ display: 'flex', gap: 12, alignItems: 'center', marginTop: 4 }}>
          <button
            type="button"
            className="btn ghost sm"
            onClick={handleGenerateQr}
          >
            <Icon name="hex" size={14} /> Tạo mã QR
          </button>
          <span className="hint">
            {qrGeneratedAt
              ? new Date(qrGeneratedAt).toLocaleString('vi-VN')
              : 'Chưa tạo mã QR'}
          </span>
        </div>
        {qrPayload && (
          <div style={{ marginTop: 10, display: 'flex', justifyContent: 'center' }}>
            <div className="qrimg">
              <canvas ref={qrCanvasRef} />
            </div>
          </div>
        )}
      </div>

      {err && <div className="err">{err}</div>}

      <button type="submit" className="btn" style={{ marginTop: 12 }} disabled={saving}>
        {saving ? 'Đang lưu...' : 'Lưu thùng ong'}
      </button>
    </form>
  );
}
