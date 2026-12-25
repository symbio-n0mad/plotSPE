"""Peak-fit result dialog for the modern GUI: a QPainter mini-plot of the ROI
counts with the fitted Gaussian(s) overlaid, plus a per-peak results table
(centroid, net area, FWHM — in channels and, when calibrated, keV). Each
peak has a button for the decay dialog (A008, count rate / activity at any
time) when the caller passes ``on_activity``."""

from __future__ import annotations

import math

from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QWidget, QFrame,
    QDialogButtonBox, QPushButton,
)

from plotspe.core.roi_stats import channel_to_kev
from .theme import palette
from plotspe.i18n import tr


def _fwhm_kev(centroid_ch, fwhm_ch, koeff):
    """FWHM in keV = E(c + w/2) - E(c - w/2), exact for a quadratic calibration."""
    return (channel_to_kev(centroid_ch + fwhm_ch / 2.0, koeff)
            - channel_to_kev(centroid_ch - fwhm_ch / 2.0, koeff))


class _FitPlot(QWidget):
    """Counts (filled steps) with the fitted model curve and peak centroids."""

    def __init__(self, colors, parent=None):
        super().__init__(parent)
        self._c = colors
        self.setMinimumSize(380, 200)
        self._counts = []
        self._lo = 0
        self._fit = None

    def set_data(self, counts, lo, fit_result):
        self._counts = [float(c) for c in counts]
        self._lo = int(lo)
        self._fit = fit_result
        self.update()

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor(self._c["field"]))
        if not self._counts:
            return
        m = 8
        r = QRectF(m, m, w - 2 * m, h - 2 * m)
        n = len(self._counts)
        ymax = max(max(self._counts), 0.0) * 1.1 or 1.0
        lo = self._lo

        def X(ch):
            return r.left() + (ch - lo) / max(n - 1, 1) * r.width()

        def Y(val):
            return r.bottom() - min(val, ymax) / ymax * r.height()

        # counts as a dim filled area
        poly = QPolygonF([QPointF(r.left(), r.bottom())])
        for i, v in enumerate(self._counts):
            poly.append(QPointF(X(lo + i), Y(v)))
        poly.append(QPointF(r.right(), r.bottom()))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(self._c["subtext"]))
        p.setOpacity(0.35)
        p.drawPolygon(poly)
        p.setOpacity(1.0)

        # fitted model curve
        if self._fit is not None:
            xs = [lo + i * (n - 1) / 200.0 for i in range(201)]
            ys = self._fit.evaluate(xs)
            curve = QPolygonF([QPointF(X(x), Y(float(y)))
                               for x, y in zip(xs, ys)])
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(self._c["accent"]), 2.0))
            p.drawPolyline(curve)
            # peak centroids
            p.setPen(QPen(QColor(self._c["marker"]), 1.0, Qt.DashLine))
            for pk in self._fit.peaks:
                if lo <= pk.centroid <= lo + n - 1:
                    p.drawLine(QPointF(X(pk.centroid), r.top()),
                               QPointF(X(pk.centroid), r.bottom()))
        p.setPen(QPen(QColor(self._c["border"]), 1.0))
        p.setBrush(Qt.NoBrush)
        p.drawRect(r)


class PeakFitDialog(QDialog):
    """Shows a :class:`plotspe.core.peaks.PeakFitResult` (from
    ``driver.fit_peaks_region``): the mini-plot plus a per-peak grid.
    ``on_activity(index, peak)`` (1-based index, the
    :class:`~plotspe.core.peaks.GaussPeak`) opens the decay dialog for a
    peak; without it there is no such button."""

    def __init__(self, fit, title, parent=None, on_activity=None):
        super().__init__(parent)
        self.setWindowTitle(tr("dialog.peak_fit.title"))
        self.setMinimumWidth(460)
        colors = palette(getattr(parent, "dark", True))
        result = fit["result"]
        koeff = fit["koeff"]
        livetime = fit["livetime"]
        calibrated = fit["calibrated"]

        self.activity_buttons = []
        root = QVBoxLayout(self)
        head = QLabel(title)
        head.setObjectName("roiPopupTitle")
        root.addWidget(head)

        plot = _FitPlot(colors)
        plot.set_data(fit["counts"], fit["lo"], result)
        root.addWidget(plot, 1)

        note = "%s · chi2/ndf = %.2f" % (
            tr("dialog.peak_fit.converged") if result.converged
            else tr("dialog.peak_fit.not_converged"),
            result.chi2 / result.ndf)
        sub = QLabel(note)
        sub.setProperty("role", "hint")
        root.addWidget(sub)

        for idx, pk in enumerate(result.peaks, 1):
            box = QFrame()
            box.setObjectName("previewLabel")  # reuse the bordered panel look
            g = QGridLayout(box)
            g.setHorizontalSpacing(18)
            g.setVerticalSpacing(3)
            rows = [(tr("dialog.peak_fit.peak"), str(idx))]
            if calibrated:
                e = channel_to_kev(pk.centroid, koeff)
                rows.append((tr("dialog.peak_fit.centroid"), "%.2f ch  ·  %.2f keV"
                             % (pk.centroid, e)))
                rows.append((tr("dialog.peak_fit.fwhm"), "%.2f ch  ·  %.2f keV"
                             % (pk.fwhm, _fwhm_kev(pk.centroid, pk.fwhm, koeff))))
            else:
                rows.append((tr("dialog.peak_fit.centroid"), "%.2f ± %.2f ch"
                             % (pk.centroid, pk.centroid_sigma)))
                rows.append((tr("dialog.peak_fit.fwhm"), "%.2f ± %.2f ch"
                             % (pk.fwhm, pk.fwhm_sigma)))
            rows.append((tr("dialog.peak_fit.net_area"), "%.0f ± %.0f" % (pk.area, pk.area_sigma)))
            if livetime:
                rows.append((tr("dialog.peak_fit.net_rate"), "%.4g /s" % (pk.area / livetime)))
            for row, (lab, val) in enumerate(rows):
                l = QLabel(lab); l.setProperty("roiPopupRole", "label")
                v = QLabel(val)
                v.setProperty("roiPopupRole", "primary" if row == 1 else "value")
                g.addWidget(l, row, 0)
                g.addWidget(v, row, 1)
            if on_activity is not None:
                btn = QPushButton(tr("dialog.peak_fit.activity"))
                btn.setToolTip(tr("dialog.peak_fit.activity_tip"))
                btn.clicked.connect(
                    lambda _=False, i=idx, p=pk: on_activity(i, p))
                g.addWidget(btn, len(rows), 0, 1, 2)
                self.activity_buttons.append(btn)
            root.addWidget(box)

        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        bb.accepted.connect(self.accept)
        root.addWidget(bb)
