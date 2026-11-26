import streamlit as st
import streamlit.components.v1 as components
import mido
import bisect
import itertools
import math
import random as _stdlib_random
import threading
import zlib


class _ThreadRandom:
    """Generatore casuale per thread: ogni sessione (thread) ha il suo flusso, quindi due utenti che generano nello stesso momento non si disturbano.
    Stessa sequenza di random.seed(seed) seguito da random.*: i brani per un seed non cambiano."""
    Random = _stdlib_random.Random
    SystemRandom = _stdlib_random.SystemRandom

    def __init__(self):
        self._loc = threading.local()

    def _rng(self):
        r = getattr(self._loc, 'r', None)
        if r is None:
            r = self._loc.r = _stdlib_random.Random()
        return r

    def __getattr__(self, name):
        return getattr(self._rng(), name)


class _ThreadOpts:
    """Opzioni modificate dall'interfaccia (kit di batteria, programmi): una copia per thread, partendo dai valori predefiniti."""

    def __init__(self, defaults):
        self._defaults, self._loc = dict(defaults), threading.local()

    def _opts(self):
        m = getattr(self._loc, 'm', None)
        if m is None:
            m = self._loc.m = dict(self._defaults)
        return m

    def get(self, key, default=None):
        return self._opts().get(key, default)

    def __getitem__(self, key):
        return self._opts()[key]

    def __setitem__(self, key, value):
        self._opts()[key] = value


random = _ThreadRandom()
import io
import json
import re
from pathlib import Path
from datetime import datetime
from collections import Counter

# ================= CONFIGURAZIONE PAGINA =================
st.set_page_config(page_title="MIDI Forge Universale", page_icon="🎛️", layout="wide")

# ================= DATABASE DEI GENERI =================
GENRES = {
    'acid': {'bpm_default': 126, 'bars_default': 92, 'kick': [1,0,0,0, 1,0,0,0, 1,0,0,0, 1,0,0,0], 'snare': [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0], 'clap': [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0], 'hat': [1,1,2,1, 1,1,2,1, 1,1,2,1, 1,1,2,1], 'bass': [1,0,1,1, 0,1,0,1, 1,0,1,0, 1,1,0,1], 'arp_density': 0.85, 'swing': 0.0},
    'afro_house': {'bpm_default': 122, 'bars_default': 192, 'kick': [1,0,0,0, 1,0,0,0, 1,0,0,0, 1,0,0,0], 'snare': [0]*16, 'clap': [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0], 'hat': [1,3,1,3, 1,3,1,3, 1,3,1,3, 1,3,1,3], 'bass': [0,0,1,0, 0,0,1,0, 0,0,1,0, 0,0,1,0], 'ghost': [0]*16, 'arp_density': 0.3, 'swing': 0.08},
    'amapiano': {'bpm_default': 112, 'bars_default': 192, 'kick': [1,0,0,0, 1,0,0,0, 1,0,0,0, 1,0,0,0], 'snare': [0]*16, 'clap': [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0], 'hat': [1,3,1,3, 1,3,1,3, 1,3,1,3, 1,3,1,3], 'bass': [0,0,1,0, 0,1,1,0, 0,0,1,0, 0,1,0,0], 'ghost': [0]*16, 'arp_density': 0.25, 'swing': 0.16},
    'ambient': {'bpm_default': 80, 'bars_default': 124, 'kick': [0]*16, 'snare': [0]*16, 'hat': [0]*16, 'bass': [0]*16, 'arp_density': 0.15, 'swing': 0.0},
    'armonico': {'bpm_default': 100, 'bars_default': 60, 'kick': [1,0,0,0, 1,0,0,0, 1,0,0,0, 1,0,0,0], 'snare': [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0], 'hat': [0,0,1,0, 0,0,1,0, 0,0,1,0, 0,0,1,0], 'bass': [1,0,0,0, 0,0,1,0, 0,0,0,0, 0,0,1,0], 'arp_density': 0.7, 'swing': 0.1},
    'breakcore': {'bpm_default': 200, 'bars_default': 52, 'kick': [1,0,0,1, 0,1,0,0, 1,0,1,0, 0,0,1,0], 'snare': [0,0,1,0, 1,0,0,1, 0,1,0,0, 1,0,0,1], 'hat': [1]*16, 'bass': [1,0,0,1, 0,0,1,0, 1,0,0,0, 0,1,0,1], 'arp_density': 0.8, 'swing': 0.05, 'meter': ['7/8', '7/8', '4/4', '13/8']},
    'chiptune': {'bpm_default': 120, 'bars_default': 48, 'kick': [1,0,0,0, 1,0,0,0, 1,0,0,0, 1,0,0,0], 'snare': [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0], 'clap': [0]*16, 'hat': [0,0,1,0, 0,0,1,0, 0,0,1,0, 0,0,1,0], 'bass': [1,0,0,0, 0,0,0,0, 1,0,0,0, 0,0,0,0], 'ghost': [0]*16, 'arp_density': 0.8, 'swing': 0.0, 'arp_sub': 2},
    'commerciale_90s': {'bpm_default': 120, 'bars_default': 60, 'kick': [1,0,0,0, 1,0,0,0, 1,0,0,0, 1,0,0,0], 'snare': [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0], 'clap': [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0], 'hat': [1,1,2,1, 1,1,2,1, 1,1,2,1, 1,1,2,1], 'bass': [1,0,0,0, 1,0,0,0, 1,0,0,0, 1,0,0,0], 'arp_density': 0.6, 'swing': 0.08},
    'deep': {'bpm_default': 124, 'bars_default': 92, 'kick': [1,0,0,0, 1,0,0,0, 1,0,0,0, 1,0,0,0], 'snare': [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0], 'clap': [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0], 'hat': [0,0,1,0, 0,0,1,0, 0,0,1,0, 0,0,1,1], 'bass': [1,0,0,0, 0,0,1,0, 0,0,0,0, 0,0,1,0], 'arp_density': 0.5, 'swing': 0.15, 'open_pad': True},
    'disco': {'bpm_default': 122, 'bars_default': 76, 'kick': [1,0,0,0, 1,0,0,0, 1,0,0,0, 1,0,0,0], 'snare': [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0], 'clap': [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0], 'hat': [1,1,2,1, 1,1,2,1, 1,1,2,1, 1,1,2,1], 'bass': [1,0,0,1, 0,0,1,0, 1,0,0,1, 0,0,1,0], 'arp_density': 0.65, 'swing': 0.2},
    'drone': {'bpm_default': 70, 'bars_default': 124, 'kick': [0]*16, 'snare': [0]*16, 'hat': [0]*16, 'bass': [1,0,0,0, 0,0,0,0, 0,0,0,0, 0,0,0,0], 'arp_density': 0.05, 'swing': 0.0},
    'drum_n_bass': {'bpm_default': 174, 'bars_default': 116, 'kick': [1,0,0,0, 0,0,1,0, 0,0,1,0, 0,0,0,0], 'snare': [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0], 'hat': [1,3,1,3, 1,3,1,3, 1,3,1,3, 1,3,1,3], 'bass': [1,0,0,1, 0,0,0,0, 1,0,0,0, 0,0,1,0], 'ghost': [0,0,0,0, 0,0,0,1, 0,1,0,0, 0,0,0,1], 'arp_density': 0.7, 'swing': 0.0},
    'dub_techno': {'bpm_default': 128, 'bars_default': 156, 'kick': [1,0,0,0, 1,0,0,0, 1,0,0,0, 1,0,0,0], 'snare': [0]*16, 'clap': [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0], 'hat': [0,0,1,0, 0,0,1,0, 0,0,1,0, 0,0,1,0], 'bass': [1,0,0,0, 0,0,0,0, 1,0,0,0, 0,0,0,0], 'arp_density': 0.4, 'swing': 0.0},
    'dubstep': {'bpm_default': 140, 'bars_default': 144, 'kick': [1,0,0,0, 0,0,0,0, 0,0,0,0, 0,0,0,0], 'snare': [0,0,0,0, 0,0,0,0, 1,0,0,0, 0,0,0,0], 'clap': [0,0,0,0, 0,0,0,0, 1,0,0,0, 0,0,0,0], 'hat': [1,3,1,3, 1,3,1,3, 1,3,1,3, 1,3,1,3], 'bass': [1,0,0,0, 0,0,0,0, 1,0,0,0, 0,0,0,0], 'ghost': [0]*16, 'arp_density': 0.25, 'swing': 0.0, 'roll32': True},
    'edm_2000s': {'bpm_default': 128, 'bars_default': 100, 'kick': [1,0,0,0, 1,0,0,0, 1,0,0,0, 1,0,0,0], 'snare': [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0], 'clap': [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0], 'hat': [1,1,2,1, 1,1,2,1, 1,1,2,1, 1,1,2,1], 'bass': [1,0,1,0, 1,0,1,0, 1,0,1,0, 1,0,1,0], 'arp_density': 0.85, 'swing': 0.0},
    'elettronico': {'bpm_default': 130, 'bars_default': 84, 'kick': [1,0,0,0, 1,0,0,0, 1,0,0,0, 1,0,0,0], 'snare': [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0], 'clap': [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0], 'hat': [0,0,1,0, 0,0,1,0, 0,0,1,0, 0,0,1,0], 'bass': [1,0,0,1, 0,0,1,0, 0,1,0,0, 1,0,0,1], 'arp_density': 0.75, 'swing': 0.0},
    'funk': {'bpm_default': 112, 'bars_default': 56, 'kick': [1,0,0,1, 0,0,0,0, 1,0,1,0, 0,0,0,0], 'snare': [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0], 'clap': [0]*16, 'hat': [2,1,1,1, 2,1,1,1, 2,1,1,1, 2,1,1,1], 'bass': [1,0,0,1, 0,1,0,0, 1,0,0,1, 0,1,0,0], 'ghost': [0,1,1,0, 0,1,0,1, 0,1,0,1, 0,1,1,1], 'arp_density': 0.6, 'swing': 0.05},      # ghost: 9 sedicesimi liberi tra i colpi principali (scheda funk: ghost note quasi ovunque)
    'future_bass': {'bpm_default': 150, 'bars_default': 80, 'kick': [1,0,0,0, 0,0,0,0, 1,0,0,0, 0,0,0,0], 'snare': [0,0,0,0, 0,0,0,0, 1,0,0,0, 0,0,0,0], 'clap': [0,0,0,0, 0,0,0,0, 1,0,0,0, 0,0,0,0], 'hat': [1,3,1,3, 1,3,1,3, 1,3,1,3, 1,3,1,3], 'bass': [1,0,0,0, 0,0,0,0, 1,0,0,0, 0,0,0,0], 'ghost': [0]*16, 'arp_density': 0.5, 'swing': 0.0, 'chord_off': 2, 'hat_triplet': True, 'roll32': True},
    'glitch': {'bpm_default': 128, 'bars_default': 60, 'kick': [1,0,0,0, 0,0,0,0, 1,0,0,0, 0,0,0,0], 'snare': [0,0,0,0, 0,0,0,0, 1,0,0,0, 0,0,0,0], 'hat': [1]*16, 'bass': [1,0,0,0, 0,0,0,1, 0,0,0,0, 1,0,0,0], 'arp_density': 0.95, 'swing': 0.1},
    'hardstyle': {'bpm_default': 150, 'bars_default': 112, 'kick': [1,0,0,0, 1,0,0,0, 1,0,0,0, 1,0,0,0], 'snare': [0]*16, 'clap': [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0], 'hat': [0,0,1,0, 0,0,1,0, 0,0,1,0, 0,0,1,0], 'bass': [0,0,1,0, 0,0,1,0, 0,0,1,0, 0,0,1,0], 'ghost': [0]*16, 'arp_density': 0.5, 'swing': 0.0, 'lead_triplet': True},
    'harsh_noise': {'bpm_default': 100, 'bars_default': 68, 'kick': [0]*16, 'snare': [0]*16, 'hat': [0]*16, 'bass': [1]*16, 'arp_density': 1.0, 'swing': 0.0, 'meter': ['7/8', '9/8', '4/4']},
    'hip_hop': {'bpm_default': 92, 'bars_default': 76, 'kick': [1,0,0,0, 0,0,1,0, 1,0,0,0, 0,0,0,0], 'snare': [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0], 'hat': [1,3,1,3, 1,3,1,3, 1,3,1,3, 1,3,1,3], 'bass': [1,0,0,0, 0,0,0,0, 1,0,0,0, 0,0,1,0], 'ghost': [0]*16, 'arp_density': 0.3, 'swing': 0.2, 'lazy': 0.12},
    'house_90s': {'bpm_default': 122, 'bars_default': 112, 'kick': [1,0,0,0, 1,0,0,0, 1,0,0,0, 1,0,0,0], 'snare': [0]*16, 'clap': [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0], 'hat': [0,0,2,0, 0,0,2,0, 0,0,2,0, 0,0,2,0], 'bass': [0,0,1,0, 0,0,1,0, 0,0,1,0, 0,0,1,0], 'ghost': [0]*16, 'arp_density': 0.3, 'swing': 0.05},
    'hyperpop': {'bpm_default': 140, 'bars_default': 56, 'kick': [1,0,0,0, 0,0,0,0, 1,0,0,0, 0,0,0,0], 'snare': [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0], 'clap': [0]*16, 'hat': [1,1,1,1, 1,0,1,1, 1,1,1,0, 1,1,1,1], 'bass': [1,0,0,0, 0,0,0,0, 1,0,0,0, 0,0,0,0], 'ghost': [0,0,0,0, 0,0,0,1, 0,0,0,0, 0,0,0,1], 'arp_density': 0.6, 'swing': 0.0, 'meter_sections': ['4/4', '4/4', '7/8', '3/4', '4/4', '4/4'], 'tempo_plan': [70, 140, 94, 120, 170, 70], 'hat_sub': True},
    'idm': {'bpm_default': 135, 'bars_default': 72, 'kick': [1,0,0,1, 0,1,0,1, 0,0,0,1, 0,0,1,0], 'snare': [0,0,1,0, 1,0,0,1, 0,0,1,0, 1,0,1,0], 'hat': [1]*16, 'bass': [1,0,0,1, 0,1,0,0, 1,0,0,1, 0,0,1,0], 'arp_density': 0.85, 'swing': 0.1},
    'industrial': {'bpm_default': 135, 'bars_default': 76, 'kick': [1,0,0,0, 1,0,0,0, 1,0,0,0, 1,0,0,0], 'snare': [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0], 'hat': [1,0,1,0, 1,0,1,0, 1,0,1,0, 1,0,1,0], 'bass': [1,0,1,0, 1,0,1,0, 1,0,1,0, 1,0,1,0], 'arp_density': 0.7, 'swing': 0.0},
    'jungle': {'bpm_default': 165, 'bars_default': 144, 'kick': [1,0,0,0, 0,0,1,0, 0,0,1,0, 0,0,0,0], 'snare': [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0], 'clap': [0]*16, 'hat': [1,3,1,3, 1,3,1,3, 1,3,1,3, 1,3,1,3], 'bass': [0,1,1,1, 0,1,1,1, 0,1,1,1, 0,1,1,1], 'ghost': [0,0,0,0, 0,0,0,1, 0,1,0,0, 0,0,0,1], 'arp_density': 0.2, 'swing': 0.15, 'chord_off': 2},
    'lowercase': {'bpm_default': 104, 'bars_default': 116, 'kick': [0]*16, 'snare': [0]*16, 'hat': [0]*16, 'bass': [0]*16, 'arp_density': 0.05, 'swing': 0.0, 'meter': ['17/8']},
    'microsound': {'bpm_default': 90, 'bars_default': 92, 'kick': [0]*16, 'snare': [0]*16, 'hat': [0]*16, 'bass': [0]*16, 'arp_density': 0.1, 'swing': 0.0},
    'minimal': {'bpm_default': 126, 'bars_default': 68, 'kick': [1,0,0,0, 1,0,0,0, 1,0,0,0, 1,0,0,0], 'snare': [0,0,0,0, 0,0,0,0, 0,0,0,0, 1,0,0,0], 'hat': [0,0,1,0, 0,0,1,0, 0,0,1,0, 0,0,1,0], 'bass': [1,0,0,0, 0,0,0,0, 0,0,0,0, 0,0,1,0], 'arp_density': 0.3, 'swing': 0.0},
    'minimal_techno': {'bpm_default': 130, 'bars_default': 92, 'kick': [1,0,0,0, 1,0,0,0, 1,0,0,0, 1,0,0,0], 'snare': [0,0,0,0, 0,0,0,0, 0,0,0,0, 1,0,0,0], 'hat': [1]*16, 'bass': [1,0,0,1, 0,0,1,0, 0,1,0,0, 1,0,0,1], 'arp_density': 0.5, 'swing': 0.0},
    'minimalismo_ritmico': {'bpm_default': 115, 'bars_default': 92, 'kick': [1,0,0,1, 0,1,0,0, 1,0,0,1, 0,0,1,0], 'snare': [0,0,1,0, 0,0,0,1, 0,1,0,0, 0,0,0,1], 'hat': [1,0,1,0, 1,0,1,0, 1,0,1,0, 1,0,1,0], 'bass': [1,0,0,0, 0,1,0,0, 0,0,1,0, 0,0,0,1], 'arp_density': 0.6, 'swing': 0.05, 'meter': ['11/8', '11/8', '15/8', '15/8']},
    'musique_concrete': {'bpm_default': 90, 'bars_default': 80, 'kick': [0]*16, 'snare': [0]*16, 'clap': [0]*16, 'hat': [0]*16, 'bass': [0]*16, 'ghost': [0]*16, 'arp_density': 0.2, 'swing': 0.0, 'meter': ['5/4', '7/8', '11/8', '3/4'], 'tempo_plan': [60, 72, 58, 90, 60], 'free_time': 240},
    'noise': {'bpm_default': 120, 'bars_default': 76, 'kick': [0]*16, 'snare': [0]*16, 'hat': [0]*16, 'bass': [1]*16, 'arp_density': 0.9, 'swing': 0.0, 'meter': ['29/16', '4/4']},
    'onkyo': {'bpm_default': 50, 'bars_default': 124, 'kick': [0]*16, 'snare': [0]*16, 'hat': [0]*16, 'bass': [0]*16, 'arp_density': 0.02, 'swing': 0.0},
    'psytrance': {'bpm_default': 145, 'bars_default': 224, 'kick': [1,0,0,0, 1,0,0,0, 1,0,0,0, 1,0,0,0], 'snare': [0]*16, 'clap': [0]*16, 'hat': [0,0,1,0, 0,0,1,0, 0,0,1,0, 0,0,1,0], 'bass': [0,1,1,1, 0,1,1,1, 0,1,1,1, 0,1,1,1], 'ghost': [0]*16, 'arp_density': 0.8, 'swing': 0.0},
    'r&b': {'bpm_default': 95, 'bars_default': 76, 'kick': [1,0,0,0, 0,0,1,0, 1,0,0,0, 0,0,0,0], 'snare': [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0], 'hat': [1,3,1,3, 1,3,1,3, 1,3,1,3, 1,3,1,3], 'bass': [1,0,0,0, 0,0,0,0, 1,0,0,0, 0,0,1,0], 'ghost': [0,0,0,0, 0,0,0,1, 0,0,0,0, 0,0,0,0], 'arp_density': 0.55, 'swing': 0.2, 'lazy': 0.12},
    'reggae': {'bpm_default': 76, 'bars_default': 68, 'kick': [0,0,0,0, 0,0,0,0, 1,0,0,0, 0,0,0,0], 'snare': [0,0,0,0, 0,0,0,0, 1,0,0,0, 0,0,0,0], 'clap': [0]*16, 'hat': [3,0,1,0, 1,0,1,0, 1,0,1,0, 1,0,1,0], 'bass': [1,0,0,1, 1,0,0,0, 1,0,0,1, 1,0,0,0], 'ghost': [0]*16, 'arp_density': 0.3, 'swing': 0.03, 'lazy': 0.1, 'chord_off': 2, 'snare_note': 37},
    'reggaeton': {'bpm_default': 95, 'bars_default': 60, 'kick': [1,0,0,0, 1,0,0,0, 1,0,0,0, 1,0,0,0], 'snare': [0,0,0,1, 0,0,1,0, 0,0,0,1, 0,0,1,0], 'clap': [0]*16, 'hat': [1,0,1,0, 1,0,1,0, 1,0,1,0, 1,0,1,0], 'bass': [1,0,0,0, 0,0,1,0, 0,0,0,0, 0,0,1,0], 'arp_density': 0.5, 'swing': 0.0},
    'jazz': {'bpm_default': 140, 'bars_default': 80, 'kick': [1,0,0,0, 1,0,0,0, 1,0,0,0, 1,0,0,0], 'snare': [0]*16, 'clap': [0]*16, 'hat': [1,0,0,0, 1,0,2,0, 1,0,0,0, 1,0,2,0], 'bass': [1,0,0,0, 1,0,0,0, 1,0,0,0, 1,0,0,0], 'ghost': [0,0,0,0, 0,0,1,0, 0,0,0,0, 0,0,1,0], 'arp_density': 0.3, 'swing': 0.0, 'lazy': 0.05, 'chord_off': 0, 'hat_note': 51, 'kick_scale': 0.45, 'pedal_hat': True},
    'soul': {'bpm_default': 95, 'bars_default': 60, 'kick': [1,0,0,0, 0,0,0,0, 1,0,0,0, 0,0,0,0], 'snare': [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0], 'hat': [1,3,1,3, 1,3,1,3, 1,3,1,3, 1,3,1,3], 'bass': [1,0,0,0, 0,0,0,0, 1,0,0,0, 0,0,1,0], 'ghost': [0,0,0,0, 0,0,0,0, 0,0,1,0, 0,0,0,0], 'arp_density': 0.6, 'swing': 0.25, 'lazy': 0.08, 'chord_off': 0},
    'soulful_house': {'bpm_default': 123, 'bars_default': 128, 'kick': [1,0,0,0, 1,0,0,0, 1,0,0,0, 1,0,0,0], 'snare': [0]*16, 'clap': [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0], 'hat': [1,3,2,3, 1,3,2,3, 1,3,2,3, 1,3,2,3], 'bass': [0,0,1,0, 0,0,1,0, 0,0,1,0, 0,0,1,0], 'ghost': [0]*16, 'arp_density': 0.3, 'swing': 0.15},
    'space_disco': {'bpm_default': 120, 'bars_default': 128, 'kick': [1,0,0,0, 1,0,0,0, 1,0,0,0, 1,0,0,0], 'snare': [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0], 'clap': [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0], 'hat': [1,1,2,1, 1,1,2,1, 1,1,2,1, 1,1,2,1], 'bass': [1,0,1,0, 1,0,1,0, 1,0,1,0, 1,0,1,0], 'ghost': [0]*16, 'arp_density': 0.6, 'swing': 0.02},
    'sperimentale': {'bpm_default': 100, 'bars_default': 72, 'kick': [1,0,0,0, 0,0,0,1, 0,1,0,0, 0,0,0,0], 'snare': [0,0,0,0, 0,1,0,0, 0,0,0,1, 0,0,0,0], 'hat': [0,1,0,0, 1,0,0,1, 0,0,1,0, 1,0,0,0], 'bass': [1,0,0,0, 0,0,1,0, 0,0,0,0, 1,0,0,1], 'arp_density': 0.7, 'swing': 0.1, 'meter': ['5/16', '7/16', '4/4']},
    'synthpop': {'bpm_default': 120, 'bars_default': 60, 'kick': [1,0,0,0, 1,0,0,0, 1,0,0,0, 1,0,0,0], 'snare': [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0], 'clap': [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0], 'hat': [0,0,1,0, 0,0,1,0, 0,0,1,0, 0,0,1,0], 'bass': [1,0,1,0, 1,0,1,0, 1,0,1,0, 1,0,1,0], 'arp_density': 0.75, 'swing': 0.0},
    'synthwave': {'bpm_default': 90, 'bars_default': 80, 'kick': [1,0,0,0, 1,0,0,0, 1,0,0,0, 1,0,0,0], 'snare': [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0], 'clap': [0]*16, 'hat': [1,0,1,0, 1,0,1,0, 1,0,1,0, 1,0,1,0], 'bass': [1]*16, 'ghost': [0]*16, 'arp_density': 0.5, 'swing': 0.02},
    'techno': {'bpm_default': 132, 'bars_default': 148, 'kick': [1,0,0,0, 1,0,0,0, 1,0,0,0, 1,0,0,0], 'snare': [0,0,0,0, 0,0,0,0, 0,0,0,0, 1,0,0,0], 'clap': [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0], 'hat': [1,1,2,1, 1,1,2,1, 1,1,2,1, 1,1,2,1], 'bass': [0,1,1,1, 0,1,1,1, 0,1,1,1, 0,1,1,1], 'arp_density': 0.75, 'swing': 0.0},
    'trance': {'bpm_default': 140, 'bars_default': 148, 'kick': [1,0,0,0, 1,0,0,0, 1,0,0,0, 1,0,0,0], 'snare': [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0], 'hat': [1,1,2,1, 1,1,2,1, 1,1,2,1, 1,1,2,1], 'bass': [0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0], 'arp_density': 0.9, 'swing': 0.0},
    'trap': {'bpm_default': 140, 'bars_default': 68, 'kick': [1,0,0,0, 0,0,1,0, 0,0,0,0, 0,0,0,0], 'snare': [0,0,0,0, 0,0,0,0, 1,0,0,0, 0,0,0,0], 'clap': [0,0,0,0, 0,0,0,0, 1,0,0,0, 0,0,0,0], 'hat': [1]*16, 'bass': [1,0,0,0, 0,0,0,0, 0,0,0,0, 0,0,0,0], 'arp_density': 0.4, 'swing': 0.0},
    'trip_hop': {'bpm_default': 80, 'bars_default': 88, 'kick': [1,0,0,0, 0,0,1,0, 0,0,0,0, 0,0,0,0], 'snare': [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0], 'clap': [0]*16, 'hat': [1,0,3,0, 1,0,3,0, 1,0,3,0, 1,0,3,0], 'bass': [1,0,0,0, 0,0,0,0, 1,0,0,0, 0,0,0,0], 'ghost': [0,0,1,0, 0,0,0,0, 0,0,1,0, 0,0,1,0], 'arp_density': 0.3, 'swing': 0.2, 'lazy': 0.12},
    'uk_garage': {'bpm_default': 132, 'bars_default': 88, 'kick': [1,0,0,0, 0,0,0,0, 1,0,0,0, 0,0,0,0], 'snare': [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0], 'clap': [0]*16, 'hat': [1,3,1,3, 1,3,1,3, 1,3,1,3, 1,3,1,3], 'bass': [0,0,1,0, 0,0,1,0, 0,0,1,0, 0,0,1,0], 'ghost': [0]*16, 'arp_density': 0.4, 'swing': 0.15},
    'underground': {'bpm_default': 135, 'bars_default': 84, 'kick': [1,0,0,0, 0,0,0,0, 1,0,0,0, 0,0,0,0], 'snare': [0,0,0,0, 0,0,0,0, 1,0,0,0, 0,0,0,0], 'clap': [0]*16, 'hat': [1,0,0,1, 0,0,1,0, 1,0,0,1, 0,0,1,0], 'bass': [1,0,0,1, 0,0,1,0, 1,0,0,1, 0,0,1,0], 'arp_density': 0.65, 'swing': 0.1, 'snare_shift': True},
    'vaporwave': {'bpm_default': 70, 'bars_default': 64, 'kick': [1,0,0,0, 0,0,0,0, 1,0,0,0, 0,0,0,0], 'snare': [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0], 'clap': [0]*16, 'hat': [3,0,3,0, 3,0,3,0, 3,0,3,0, 3,0,3,0], 'bass': [1,0,0,0, 0,0,0,0, 1,0,0,0, 0,0,0,0], 'ghost': [0]*16, 'arp_density': 0.3, 'swing': 0.2, 'lazy': 0.1},
}

NOTE_NAMES = ['C','C#','D','D#','E','F','F#','G','G#','A','A#','B']
SCALES = {'Minore naturale': [0,2,3,5,7,8,10], 'Maggiore': [0,2,4,5,7,9,11], 'Dorico': [0,2,3,5,7,9,10], 'Frigio': [0,1,3,5,7,8,10],
          'Misolidio': [0,2,4,5,7,9,10], 'Minore armonica': [0,2,3,5,7,8,11], 'Pentatonica minore': [0,3,5,7,10]}
TICKS_BEAT = 480

# ================= STANDARD GENERAL MIDI =================
DRUM_CH = 9
GM_KICK = 36
GM_SNARE = 38
GM_CLAP = 39
GM_HAT_CLOSED = 42
GM_HAT_OPEN = 46
GM_RIDE = 51          # ride (jazz): scelto con 'hat_note': 51 nella definizione del genere
GM_TOM_HIGH = 50
GM_RIMSHOT = 37

# ================= FUNZIONI AUSILIARIE =================

def _root_to_key_name(root, is_minor):
    return NOTE_NAMES[root] + ('m' if is_minor else '')

def _is_minor_scale(scale):
    return 3 in scale

_KEY_MAJOR = ['C', 'Db', 'D', 'Eb', 'E', 'F', 'F#', 'G', 'Ab', 'A', 'Bb', 'B']
_KEY_MINOR = ['Cm', 'C#m', 'Dm', 'Ebm', 'Em', 'Fm', 'F#m', 'Gm', 'G#m', 'Am', 'Bbm', 'Bm']

def _compute_key_signature(root, scale):
    # nomi validi per il meta-evento key_signature di mido
    return (_KEY_MINOR if _is_minor_scale(scale) else _KEY_MAJOR)[root % 12]

def _pair_events(events):
    """Accoppia note-on/note-off per (canale, altezza) in ordine FIFO. Funziona anche con eventi riordinati per tick (humanize)
    e con note sovrapposte sulla stessa altezza. Ritorna [(start, end, pitch, vel, channel)]."""
    pending, out = {}, []
    for e in sorted(events, key=lambda x: (x['tick'], x['type'] != 'off')):
        key = (e.get('channel', 0), e['pitch'])
        if e['type'] == 'on':
            pending.setdefault(key, []).append(e)
        else:
            q = pending.get(key)
            if q:
                on = q.pop(0)
                s = int(on['tick'])
                out.append((s, max(int(e['tick']), s + 1), key[1], on['vel'], key[0]))
    return out

def _compute_note_durations(events):
    return [{'tick': s, 'dur': en - s, 'pitch': p, 'vel': v, 'channel': ch} for s, en, p, v, ch in _pair_events(events)]

def notes_from_midi(mid):
    """Note melodiche (canale batteria escluso) con durata; tick scalati a TICKS_BEAT."""
    scale_t = TICKS_BEAT / mid.ticks_per_beat
    out = []
    for ti, track in enumerate(mid.tracks):
        t, pending = 0, {}

        def close(key, end):
            st, vel = pending.pop(key)
            out.append({'pitch': key[1], 'tick': int(round(st * scale_t)),
                        'dur': max(1, int(round((end - st) * scale_t))), 'vel': vel, 'track': ti})

        for msg in track:
            t += msg.time
            if msg.type not in ('note_on', 'note_off') or msg.channel == DRUM_CH:
                continue
            key = (msg.channel, msg.note)
            if msg.type == 'note_on' and msg.velocity > 0:
                if key in pending: close(key, t)
                pending[key] = (t, msg.velocity)
            elif key in pending:
                close(key, t)
        for key in list(pending):
            close(key, pending[key][0] + mid.ticks_per_beat // 4)
    return out

def extract_notes(mid_file):
    return notes_from_midi(mido.MidiFile(file=mid_file))

def extract_dna(notes):
    all_pc, low_pc = Counter(), Counter()
    for n in notes:
        pc = n['pitch'] % 12
        all_pc[pc] += 1
        if n['pitch'] < 60: low_pc[pc] += 1
    root = (low_pc or all_pc).most_common(1)[0][0]
    intervals = sorted({(pc - root) % 12 for pc in all_pc})
    if len(intervals) < 4:
        for i in (3, 5, 7, 10):
            if i not in intervals: intervals.append(i)
        intervals = sorted(set(intervals))
    if 0 not in intervals: intervals.insert(0, 0)
    return root, intervals

def snap_to_scale(pitch, root, scale):
    octave = (pitch - root) // 12
    note_in_octave = (pitch - root) % 12
    closest = min(scale, key=lambda x: abs(x - note_in_octave))
    return root + (octave * 12) + closest

# ================= STRUTTURA PER GENERE: TIMELINE A STRATI =================
# Ogni genere ha la sua timeline: sezioni con nome, battute e STRATI attivi. Gli strati entrano ed escono come nelle guide
# di arrangiamento (es. Deep House: intro kick+hat+pad -> groove: +basso +clap +open hat -> armonia: +accordi +perc -> hook ...).
#   batteria : kick hat clap(snare+clap sul backbeat) open(open hat sui levare) perc fill(fill ogni 8 battute)
#              roll(rullata di snare nelle ultime 4 battute) rolls(rullata corta e piano, ultime 2)
#   melodici : bass bassl(basso sui battiti, piano) pad chords(stab) chordsl(accordi lunghi) arp arpl(arp rado) lead leadl(lead rado)
# Gli strati melodici che entrano di nuovo salgono di volume in 4 battute (ingresso morbido, niente tagli netti).
LAYER_TOKENS = frozenset('kick hat clap open perc bass bassl pad chords chordsl arp arpl lead leadl roll rolls fill event'.split())
EVENT = frozenset({'event'})   # un suono isolato e piano per battuta (Lowercase, Onkyo)
MELODIC = frozenset('bass bassl pad chords chordsl arp arpl lead leadl'.split())
DRUM_LAYERS = frozenset('kick hat clap open perc roll rolls fill'.split())
FAMILY = {'bass': 'bass', 'bassl': 'bass', 'pad': 'pad', 'chords': 'chords', 'chordsl': 'chords',
          'arp': 'arp', 'arpl': 'arp', 'lead': 'lead', 'leadl': 'lead'}
SYN_FACTOR = {'arp': 1.0, 'lead': 1.0, 'chords': 0.85, 'arpl': 0.5, 'leadl': 0.5, 'chordsl': 0.5, 'pad': 0.5}

TIMELINES = {
 'acid': [('Intro DJ 1', 8, 'kick'),                                              # guida Acid: parte la cassa sola, poi gli hi-hat, infine la linea acid filtrata/chiusa
          ('Intro DJ 2', 8, 'kick hat'),
          ('Intro DJ 3', 16, 'kick hat bassl'),
          ('Groove building', 32, 'kick hat perc bass'),                            # il groove si stabilisce e il cutoff della 303 si apre gradualmente
          ('Main 1', 32, 'kick hat clap perc bass fill'),
          ('Breakdown', 16, 'bass pad'),                                            # esce la cassa: restano la 303 e le atmosfere
          ('Build-up', 8, 'hat bass pad roll'),
          ('Drop / Main 2', 48, 'kick hat clap open perc bass chordsl fill'),       # rientro: 303 piu' aperta e aggressiva (cutoff e risonanza piu' alti), stab secondari
          ('Outro 1', 8, 'kick hat clap perc bass'),                                # outro DJ-friendly: la 303 si chiude, le percussioni scompaiono, resta la cassa
          ('Outro 2', 8, 'kick hat bass'),
          ('Outro 3', 8, 'kick')],
 'afro_house': [('Intro progressiva', 32, 'hat perc pad chordsl'),                 # scheda Afro House: intro con pad, Rhodes e percussioni leggere, il kick entra dopo
          ('Build-up', 32, 'kick hat perc bass pad chordsl'),
          ('Peak / Main 1', 32, 'kick hat clap open perc bass pad chords lead'),
          ('Breakdown', 16, 'perc pad chords lead'),
          ('Main 2 / Secondo drop', 48, 'kick hat clap open perc bass pad chords arp lead fill'),
          ('Outro', 32, 'kick hat perc pad')],
 'amapiano': [('Intro atmosferica', 32, 'hat perc pad chordsl bassl'),               # scheda Amapiano: intro atmosferica con accordi, shaker e log drum lontano
          ('Build', 32, 'kick hat perc bassl pad chords'),
          ('Groove principale', 48, 'kick hat clap perc bass pad chords lead'),
          ('Bridge', 32, 'hat perc pad chords leadl'),                                 # percussioni ridotte, accordi in evidenza
          ('Secondo picco', 32, 'kick hat clap open perc bass pad chords arp lead fill'),
          ('Outro', 16, 'hat perc bassl pad')],
 'ambient': [('Fade in', 32, 'pad'),
          ('Evoluzione 1', 32, 'pad chordsl'),
          ('Trasformazione', 32, 'chordsl leadl'),
          ('Sovrapposizione', 32, 'pad chordsl arp leadl'),
          ('Fade out', 32, 'pad')],
 'armonico': [('Intro armonica', 8, 'pad chordsl'),
          ('Sezione A', 16, 'kick hat clap bass chords leadl'),
          ("Sezione A'", 8, 'kick hat clap bass pad chords lead arpl'),
          ('Sezione B', 16, 'kick hat clap bass chords lead arp'),
          ('Bridge / modulazione', 8, 'pad chordsl leadl'),
          ('Ritorno tema', 16, 'kick hat clap bass pad chords lead arp'),
          ('Outro', 24, 'pad chordsl')],
 'breakcore': [('Intro', 8, 'hat perc arpl leadl'),
          ('Sezione A', 16, 'kick hat clap perc bass fill'),
          ('Sezione B', 8, 'kick hat clap perc bass arpl fill'),
          ('Transizione', 8, 'hat clap perc bass rolls'),
          ('Sezione C', 16, 'kick hat clap perc bass arp lead fill'),
          ('Finale', 16, 'kick hat clap open perc bass pad chords arp lead fill')],
 'chiptune': [('Intro', 8, 'hat arp'),
          ('Verse', 8, 'kick hat clap bass lead'),
          ('Chorus', 16, 'kick hat clap perc bass chords arp lead fill'),
          ('Bridge', 8, 'arp'),
          ('Chorus finale', 8, 'kick hat clap perc bass chords arp lead fill')],
 'commerciale_90s': [('Intro', 8, 'kick hat arpl'),
          ('Strofa 1', 16, 'kick hat clap bass chordsl leadl'),
          ('Pre-chorus', 8, 'kick hat clap bass pad roll'),
          ('Ritornello', 16, 'kick hat clap open perc bass pad chords arp lead fill'),
          ('Strofa 2', 16, 'kick hat clap open bass chordsl leadl arpl'),
          ('Pre-chorus 2', 8, 'kick hat clap bass pad roll'),
          ('Ritornello 2', 16, 'kick hat clap open perc bass pad chords arp lead fill'),
          ('Bridge', 8, 'pad chordsl bassl'),
          ('Ritornello finale', 16, 'kick hat clap open perc bass pad chords arp lead fill'),
          ('Outro', 16, 'kick hat bass')],
 'deep': [('Intro DJ', 16, 'kick hat pad'),
          ('Groove base', 16, 'kick hat clap open bass pad'),
          ('Armonia', 16, 'kick hat clap open perc bass pad chords'),
          ('Hook / Main 1', 16, 'kick hat clap open perc bass pad chords arpl lead'),
          ('Breakdown breve', 8, 'kick hat perc pad chordsl'),
          ('Build-up soft', 8, 'kick hat open bass pad chordsl rolls'),
          ('Main 2', 32, 'kick hat clap open perc bass pad chords arp lead fill'),
          ('Outro DJ', 16, 'kick hat bass')],
 'disco': [('Intro vamp', 32, 'kick hat open bass chords'),
          ('Strofa 1', 16, 'kick hat open clap bass chords leadl arpl'),
          ('Ritornello', 16, 'kick hat open clap perc bass chords arp lead fill'),
          ('Strofa 2', 16, 'kick hat open clap bass chords leadl arpl'),
          ('Ritornello 2', 16, 'kick hat open clap perc bass chords arp lead fill'),
          ('Breakdown strumentale', 16, 'kick hat open bass chords arp'),
          ('Ritornello finale', 16, 'kick hat open clap perc bass chords arp lead fill'),
          ('Outro vamp', 16, 'kick hat open bass chords')],
 'drone': [('Tono fondamentale', 32, 'pad'),
          ('Armoniche', 32, 'pad chordsl'),
          ('Morphing', 32, 'pad bass chordsl'),
          ('Dissolvenza', 32, 'pad')],
 'drum_n_bass': [('Intro', 32, 'hat pad leadl'),
          ('Tension / Build', 16, 'kick hat pad roll'),
          ('Drop 1', 32, 'kick hat clap bass fill'),
          ('Breakdown', 16, 'pad lead'),
          ('Build 2', 16, 'kick hat pad roll'),
          ('Drop 2', 32, 'kick hat clap perc bass arp lead fill'),
          ('Outro', 16, 'pad')],
 'dub_techno': [('Intro sommersa', 32, 'kick pad'),
          ('Groove dub', 32, 'kick hat open pad bass chords'),
          ('Evoluzione', 32, 'kick hat open pad bass chords perc'),
          ('Breakdown dub', 16, 'pad chords'),
          ('Ritorno', 32, 'kick hat open pad bass chords perc'),
          ('Outro', 16, 'kick pad')],
 'dubstep': [('Intro', 16, 'hat pad leadl'),
          ('Build-up', 16, 'hat pad roll'),
          ('Drop 1', 16, 'kick hat clap bass fill'),
          ('Mid-section', 16, 'kick hat clap perc bass arpl'),
          ('Breakdown', 16, 'pad lead'),
          ('Build 2', 16, 'kick hat pad roll'),
          ('Drop 2', 32, 'kick hat clap perc bass pad lead arp fill'),
          ('Outro', 16, 'pad')],
 'edm_2000s': [('Intro', 16, 'kick hat arpl'),
          ('Build 1', 16, 'kick hat pad arpl roll'),
          ('Drop 1', 32, 'kick hat clap open perc bass chords lead fill'),
          ('Breakdown', 16, 'pad lead'),
          ('Build 2', 16, 'kick hat pad chords roll'),
          ('Drop 2', 32, 'kick hat clap open perc bass pad chords arp lead fill'),
          ('Outro', 16, 'kick hat bass')],
 'elettronico': [('Intro', 16, 'kick hat'),
          ('Build', 16, 'kick hat clap open bass'),
          ('Main / Drop', 32, 'kick hat clap open perc bass pad chords lead'),
          ('Breakdown', 16, 'pad chordsl'),
          ('Build 2', 16, 'hat pad chords arp roll'),
          ('Drop 2', 32, 'kick hat clap open perc bass pad chords arp lead fill'),
          ('Outro', 16, 'kick hat bass')],
 'funk': [('Intro', 8, 'kick hat clap chords'),
          ('Riff principale', 8, 'kick hat clap bass chords lead'),
          ('Strofa', 16, 'kick hat clap bass chords leadl'),
          ('Ritornello / Vamp', 16, 'kick hat clap perc bass chords lead arp fill'),
          ('Strofa 2', 16, 'kick hat clap perc bass chords leadl'),
          ('Bridge', 8, 'bass chords'),
          ('Assolo', 8, 'kick hat clap bass chords lead'),
          ('Finale', 16, 'kick hat clap open perc bass chords arp lead fill')],
 'future_bass': [('Intro', 8, 'pad bassl leadl'),
          ('Build-up', 8, 'hat pad chordsl roll'),
          ('Drop 1', 8, 'kick hat clap bass pad chords lead arp fill'),
          ('Breakdown / Verse', 16, 'pad lead'),
          ('Build 2', 8, 'hat pad chords roll'),
          ('Drop 2', 24, 'kick hat clap perc bass pad chords arp lead fill'),
          ('Outro', 8, 'pad')],
 'glitch': [('Intro', 8, 'hat arpl'),
          ('Beat', 8, 'kick hat clap perc fill'),
          ('Evoluzione', 16, 'kick hat clap perc bass arp'),
          ('Breakdown', 8, 'pad arpl'),
          ('Ritorno', 16, 'kick hat clap perc bass arp lead fill')],
 'hardstyle': [('Intro noise', 16, 'kick hat pad'),
          ('Melodic section', 32, 'kick hat clap bass pad arp lead'),
          ('Build-up', 16, 'hat pad arp lead roll'),
          ('Pausa', 8, ''),
          ('Climax / Drop', 24, 'kick hat clap open perc bass pad chords arp lead fill'),
          ('Outro noise', 16, 'kick pad')],
 'harsh_noise': [('Wall 1', 16, 'pad arp'),
          ('Wall 2', 16, 'pad bass arp lead'),
          ('Blocco dinamico', 16, 'bass lead'),
          ('Wall finale', 16, 'pad bass arp lead chords')],
 'hip_hop': [('Intro', 4, 'hat chordsl'),
          ('Beat completo', 4, 'kick hat clap bass'),
          ('Strofa 1', 16, 'kick hat clap bass chordsl leadl'),
          ('Hook', 8, 'kick hat clap bass pad chords lead'),
          ('Strofa 2', 16, 'kick hat clap perc bass chordsl leadl'),
          ('Hook 2', 8, 'kick hat clap bass pad chords lead fill'),
          ('Bridge', 8, 'pad chordsl'),
          ('Strofa 3 / Hook', 16, 'kick hat clap open perc bass pad chords arp lead fill'),
          ('Outro', 16, 'pad chordsl')],
 'house_90s': [('Intro DJ', 16, 'kick hat perc'),
          ('Groove base', 16, 'kick hat clap open bass'),
          ('Strofe', 16, 'kick hat clap open bass pad chords lead'),
          ('Ritornello', 16, 'kick hat clap open perc bass pad chords arp lead fill'),
          ('Midsection', 16, 'kick hat clap open bass pad'),
          ('Ritornello 2', 16, 'kick hat clap open perc bass pad chords arp lead fill'),
          ('Outro DJ', 16, 'kick hat')],
 'hyperpop': [('Intro', 8, 'pad leadl hat'),
          ('Blocco 1', 8, 'kick hat clap perc bass fill'),
          ('Blocco 2', 8, 'hat clap perc arpl lead'),
          ('Momento pop', 8, 'kick hat clap bass pad chords lead'),
          ('Climax', 16, 'kick hat clap open perc bass pad chords arp lead fill'),
          ('Dissoluzione', 8, 'arpl hat')],
 'idm': [('Intro', 8, 'pad arpl'),
          ('Sezione 1', 8, 'kick hat clap perc'),
          ('Sezione 2', 16, 'kick hat clap perc bass arp lead'),
          ('Breakdown', 8, 'pad arpl'),
          ('Sezione 3', 16, 'kick hat clap perc bass arp lead fill')],
 'industrial': [('Intro', 16, 'kick hat arpl'),
          ('Verse', 16, 'kick hat clap bass'),
          ('Chorus', 16, 'kick hat clap open perc bass chords lead arp'),
          ('Bridge', 16, 'pad bassl'),
          ('Finale', 16, 'kick hat clap open perc bass pad chords arp lead fill')],
 'jungle': [('Intro', 16, 'pad chordsl leadl'),
          ('Build', 16, 'hat perc roll'),
          ('Drop 1', 32, 'kick hat clap perc bass fill'),
          ('Sezione dub', 16, 'pad chords perc'),
          ('Build 2', 16, 'hat perc roll'),
          ('Drop 2', 32, 'kick hat clap perc bass arp lead fill'),
          ('Outro', 16, 'pad')],
 'lowercase': [('Silenzio', 8, ''),
          ('Evento 1', 1, 'event'),
          ('Silenzio 2', 15, ''),
          ('Eventi ravvicinati', 2, 'event'),
          ('Silenzio 3', 22, ''),
          ('Evento 2', 2, 'event')],
 'microsound': [('Nube 1', 16, 'arpl'),
          ('Aumento densita', 16, 'arp'),
          ('Nube 2', 16, 'arp lead'),
          ('Dissolvenza', 16, 'arpl')],
 'minimal': [('Cellula 1', 16, 'kick hat bass'),
          ('Cellula 2', 16, 'kick hat bass arpl'),
          ('Addizione', 16, 'kick hat clap bass arp'),
          ('Sottrazione', 16, 'kick hat bass arpl'),
          ('Ritorno', 16, 'kick hat clap bass arp')],
 'minimal_techno': [('Intro loop', 32, 'kick hat'),
          ('Evoluzione 1', 32, 'kick hat perc bass'),
          ('Evoluzione 2', 32, 'kick hat perc bass arpl'),
          ('Evoluzione 3', 32, 'kick hat clap perc bass arp'),
          ('Outro loop', 32, 'kick hat')],
 'minimalismo_ritmico': [('Pattern 1', 15, 'kick hat'),
          ('Pattern 2', 15, 'kick hat perc bass'),
          ('Pattern 3', 15, 'kick hat clap perc bass arpl'),
          ('Trasformazione', 15, 'kick hat clap perc bass arp lead'),
          ('Dissoluzione', 15, 'kick hat bass arpl')],
 'musique_concrete': [('Materiale A', 16, 'arpl event'),
          ('Trasformazione', 16, 'arp leadl'),
          ('Sovrapposizione', 16, 'arp lead pad'),
          ('Montaggio', 16, 'leadl event'),
          ('Dissoluzione', 16, 'arpl event')],
 'noise': [('Texture 1', 16, 'pad'),
          ('Texture 2', 16, 'pad bass arpl'),
          ('Muro di rumore', 16, 'pad bass arp lead'),
          ('Silenzio', 8, ''),
          ('Texture 3', 16, 'pad arpl')],
 'onkyo': [('Silenzio', 8, ''),
          ('Gesto 1', 1, 'event'),
          ('Silenzio 2', 11, ''),
          ('Gesto 2 + risposta', 2, 'event'),
          ('Silenzio 3', 18, ''),
          ('Dialogo', 4, 'event arpl')],
 'psytrance': [('Intro ipnotica', 32, 'kick hat bass pad arpl'),
          ('Build 1', 32, 'kick hat open bass pad arp roll'),
          ('First Break', 32, 'pad arpl lead'),                                       # il break toglie la batteria e il basso (scheda Psytrance); il ritorno del kick usa la pausa prima del drop
          ('Drop 1 (Groove)', 32, 'kick hat open perc bass pad arp lead fill'),
          ('Second Break', 32, 'pad arpl lead'),
          ('Peak', 32, 'kick hat open perc bass pad chords arp lead fill'),
          ('Outro', 32, 'kick hat bass')],
 'r&b': [('Intro', 8, 'pad chordsl'),
          ('Strofa 1', 16, 'kick hat clap bass chords leadl'),
          ('Pre-chorus', 8, 'kick hat clap bass pad rolls'),
          ('Ritornello', 12, 'kick hat clap open perc bass pad chords arp lead'),
          ('Strofa 2', 16, 'kick hat clap perc bass chords leadl arpl'),
          ('Ritornello 2', 12, 'kick hat clap open perc bass pad chords arp lead'),
          ('Bridge', 8, 'pad chordsl bassl'),
          ('Ritornello finale', 16, 'kick hat clap open perc bass pad chords arp lead fill')],
 'reggae': [('Intro', 4, 'kick hat bass chords'),
          ('Verse 1', 16, 'kick clap hat bass chords pad leadl'),
          ('Chorus', 8, 'kick clap hat perc bass chords pad arp lead'),
          ('Verse 2', 16, 'kick clap hat bass chords pad leadl'),
          ('Chorus 2', 8, 'kick clap hat perc bass chords pad arp lead'),
          ('Bridge / Dub', 8, 'kick clap hat bass'),
          ('Chorus finale', 8, 'kick clap hat perc bass chords pad arp lead fill')],
 'reggaeton': [('Intro', 8, 'kick clap hat'),
          ('Beat completo', 8, 'kick clap hat perc bass'),
          ('Strofa 1', 8, 'kick clap hat bass chordsl leadl'),
          ('Hook', 8, 'kick clap hat perc bass pad chords lead'),
          ('Strofa 2', 8, 'kick clap hat perc bass chordsl leadl'),
          ('Hook 2', 8, 'kick clap hat perc bass pad chords lead fill'),
          ('Bridge', 8, 'clap hat pad bassl'),
          ('Hook finale', 16, 'kick clap hat open perc bass pad chords arp lead fill'),
          ('Outro', 24, 'kick clap hat')],
 'jazz': [('Intro', 4, 'hat bass chords'),
          ('Tema A', 8, 'kick hat clap bass chords lead'),
          ('Tema A2', 8, 'kick hat clap bass chords lead'),
          ('Ponte', 8, 'kick hat clap bass chords leadl'),
          ('Tema A3', 8, 'kick hat clap bass chords lead'),
          ('Assolo 1', 16, 'kick hat clap bass chords leadl'),
          ('Assolo 2', 16, 'kick hat clap bass chords leadl'),
          ('Tema finale', 8, 'kick hat clap bass chords lead'),
          ('Outro', 4, 'hat bass chords fill')],
 'soul': [('Intro', 4, 'kick hat clap bass chords'),
          ('Strofa 1', 16, 'kick hat clap bass chords leadl arpl'),
          ('Pre-chorus', 8, 'kick hat clap bass chords arp rolls'),
          ('Ritornello', 12, 'kick hat clap perc bass pad chords arp lead'),
          ('Strofa 2', 16, 'kick hat clap perc bass chords leadl arpl'),
          ('Ritornello 2', 12, 'kick hat clap perc bass pad chords arp lead'),
          ('Bridge / Vamp', 12, 'kick hat clap bass pad chords arp'),
          ('Finale', 16, 'kick hat clap perc bass pad chords arp lead fill')],
 'soulful_house': [('Intro DJ', 32, 'kick pad chordsl leadl'),
          ('Verse 1', 16, 'kick hat clap open bass pad chords leadl'),
          ('Pre-chorus', 8, 'kick hat clap bass pad chordsl arpl rolls'),
          ('Chorus', 16, 'kick hat clap open perc bass pad chords arp lead'),
          ('Verse 2', 16, 'kick hat clap open bass pad chords leadl arpl'),
          ('Breakdown', 8, 'pad chordsl lead'),
          ('Rebuild / Drop', 16, 'kick hat clap open perc bass pad chords arp lead fill'),
          ('Chorus finale', 16, 'kick hat clap open perc bass pad chords arp lead fill')],
 'space_disco': [('Intro vamp', 32, 'kick hat open bass arpl'),
          ('Verse', 16, 'kick hat open clap bass chords arp leadl'),
          ('Chorus', 16, 'kick hat open clap perc bass pad chords arp lead fill'),
          ('Verse 2', 16, 'kick hat open clap bass chords arp leadl'),
          ('Breakdown strumentale', 16, 'kick hat open bass pad chords arp'),
          ('Chorus finale', 16, 'kick hat open clap perc bass pad chords arp lead fill'),
          ('Outro vamp', 16, 'kick hat open bass')],
 'sperimentale': [('Processo 1', 8, 'hat arpl'),
          ('Processo 2', 8, 'kick clap bass arpl'),
          ('Processo 3', 8, 'hat perc bass arp lead'),
          ('Dissoluzione', 8, 'arpl')],
 'synthpop': [('Intro', 8, 'kick hat leadl arpl'),
          ('Verse 1', 8, 'kick hat clap bass arp leadl'),
          ('Chorus', 16, 'kick hat clap open perc bass chords arp lead fill'),
          ('Verse 2', 16, 'kick hat clap bass arp leadl chordsl'),
          ('Chorus 2', 8, 'kick hat clap open perc bass chords arp lead fill'),
          ('Bridge', 8, 'pad chordsl bassl'),
          ('Chorus finale', 8, 'kick hat clap open perc bass pad chords arp lead fill'),
          ('Outro', 8, 'kick hat bass')],
 'synthwave': [('Intro', 8, 'kick hat arpl pad'),
          ('Verse', 16, 'kick hat clap bass arp lead'),
          ('Chorus', 16, 'kick hat clap open perc bass pad chords arp lead fill'),
          ('Verse 2', 16, 'kick hat clap bass pad arp leadl'),
          ('Bridge', 8, 'pad arp'),
          ('Chorus finale', 16, 'kick hat clap open perc bass pad chords arp lead fill')],
 'techno': [('Intro 1', 2, 'kick'),      # scala (guida Techno + richiesta): uno strato alla volta ogni 2 battute, l'outro e' lo specchio dell'intro
          ('Intro 2', 2, 'kick hat'),
          ('Intro 3', 2, 'kick hat perc'),
          ('Intro 4', 2, 'kick hat perc clap open'),
          ('Intro 5', 2, 'kick hat perc clap open bass'),
          ('Intro 6', 2, 'kick hat perc clap open bass chords'),
          ('Intro 7', 2, 'kick hat perc clap open bass chords pad'),
          ('Intro 8', 2, 'kick hat perc clap open bass chords pad arp'),
          ('Main 1 / First Drop', 64, 'kick hat perc clap open bass chords pad arp fill'),
          ('Breakdown', 16, 'perc pad leadl'),                                  # si toglie il kick (e il basso): restano pad, percussioni e una melodia sottile
          ('Build-up', 16, 'hat pad roll'),                                      # tensione prima del ritorno
          ('Second Drop / Variation', 64, 'kick hat perc clap open bass chords pad arp lead fill'),
          ('Outro 1', 2, 'kick hat perc clap open bass chords pad arp'),
          ('Outro 2', 2, 'kick hat perc clap open bass chords pad'),
          ('Outro 3', 2, 'kick hat perc clap open bass chords'),
          ('Outro 4', 2, 'kick hat perc clap open bass'),
          ('Outro 5', 2, 'kick hat perc clap open'),
          ('Outro 6', 2, 'kick hat perc'),
          ('Outro 7', 2, 'kick hat'),
          ('Outro 8', 2, 'kick')],                                                 # l'uscita e' lo specchio dell'intro: ultime 2 battute solo kick
 'trance': [('Intro lunga', 64, 'kick hat pad arpl'),
          ('Main 1', 32, 'kick hat clap open bass pad arpl lead'),
          ('Breakdown', 32, 'pad chordsl lead'),
          ('Build', 16, 'hat pad chords arp roll'),
          ('Drop', 32, 'kick hat clap open perc bass pad chords arp lead fill'),
          ('Outro', 16, 'pad')],
 'trap': [('Intro', 8, 'pad leadl bassl'),
          ('Hook', 8, 'kick hat clap perc bass pad lead'),
          ('Strofa 1', 16, 'kick hat clap bass pad leadl'),
          ('Hook 2', 16, 'kick hat clap perc bass pad lead arp fill'),
          ('Strofa 2', 16, 'kick hat clap bass pad leadl'),
          ('Bridge', 8, 'pad leadl'),
          ('Hook finale', 16, 'kick hat clap perc bass pad lead arp fill'),
          ('Outro', 8, 'pad leadl bassl')],
 'trip_hop': [('Intro', 8, 'kick hat pad chordsl'),
          ('Verse 1', 16, 'kick hat clap bass chords leadl'),
          ('Pre-chorus', 8, 'kick hat clap bass pad chordsl arpl rolls'),
          ('Chorus', 16, 'kick hat clap perc bass pad chords arp lead'),
          ('Verse 2', 16, 'kick hat clap perc bass chords leadl'),
          ('Bridge', 8, 'pad lead'),
          ('Chorus finale', 16, 'kick hat clap open perc bass pad chords arp lead fill')],
 'uk_garage': [('Intro', 8, 'hat pad leadl'),
          ('Verse 1', 16, 'kick hat clap bass leadl'),
          ('Pre-chorus', 8, 'kick hat clap bass pad arp rolls'),
          ('Chorus', 16, 'kick hat clap open perc bass pad chords arp lead fill'),
          ('Verse 2', 16, 'kick hat clap perc bass leadl arpl'),
          ('Bridge', 8, 'pad arp'),
          ('Chorus finale', 16, 'kick hat clap open perc bass pad chords arp lead fill')],
 'underground': [('Intro', 8, 'pad leadl bassl'),
          ('Beat drill', 8, 'kick hat clap bass'),
          ('Strofa 1', 16, 'kick hat clap bass pad leadl'),
          ('Hook', 8, 'kick hat clap perc bass pad chords lead arp'),
          ('Strofa 2', 16, 'kick hat clap perc bass pad leadl'),
          ('Hook 2', 8, 'kick hat clap perc bass pad chords lead arp fill'),
          ('Bridge', 8, 'pad chordsl bassl'),
          ('Hook finale', 16, 'kick hat clap open perc bass pad chords arp lead fill')],
 'vaporwave': [('Intro', 16, 'pad leadl'),
          ('Sezione A', 16, 'kick hat clap bass pad chords lead'),
          ('Sezione B', 16, 'kick hat clap bass pad chords arp lead'),
          ('Ritorno A', 16, 'kick hat clap bass pad chords arp lead')],
}

def _parse_timeline(rows):
    out = []
    for name, bars, layers in rows:
        ls = frozenset(layers.split())
        assert ls <= LAYER_TOKENS, (name, ls - LAYER_TOKENS)
        assert bars > 0, (name, bars)
        out.append((name, bars, ls))
    return out

if set(TIMELINES) != set(GENRES):
    raise ValueError(f"TIMELINES e GENRES non coincidono: {sorted(set(TIMELINES) ^ set(GENRES))}")
for _k, _v in GENRES.items():
    _tl = _parse_timeline(TIMELINES[_k])
    _v['timeline'] = _tl
    _v['bars_default'] = sum(b for _n, b, _l in _tl)

# Stile armonico e di basso per genere: probabilita' di accordi di settima / nona (per brano) e carattere del basso.
#   acid: accenti, slide (note legate) e salti d'ottava | octave: ottave alternate (disco) | long: sub 808 lungo (trap)
#   reese: note sostenute + seconda traccia leggermente scordata (pitch bend) con filtro che si muove (DnB)
#   rolling: basso fisso sulla tonica tra i kick (techno) | offbeat: basso sui levare (trance) | sync: sincopato (deep)
GENRE_STYLE = {
    'acid': dict(seventh=0.5, bass_style='acid', pad_lo=62, chords_lo=64),      # pad e accordi sopra la banda della 303 (80-250 Hz)
    # perc_layers: (nome, altezze GM, probabilita' per sedicesimo, velocity, micro-offset medio/deviazione in tick). Distribuzioni da 3 MIDI Afro House di Notebin (generatore, non musica reale)
    # e dalla scheda Afro House (poliritmia: shaker in sedicesimi, conga in sincope, bongo, tom come marcatori, campana; percussioni leggermente dietro la griglia).
    'afro_house': dict(seventh=0.5, perc_layers=[
        ('shaker', [70]*4 + [69]*4 + [82], [.67,.67,1,.67, .67,.67,1,.67, .67,.67,1,.67, .67,.67,1,.67], (57, 90), (8, 10)),
        ('conga',  [64]*4 + [63]*3 + [62]*3, [1,.17,0,1, .67,.33,1,.33, .33,0,.67,.67, 0,.33,1,0], (70, 112), (8, 10)),
        ('bongo',  [60, 60, 61], [0,.17,.33,0, 0,.5,0,.33, 0,.67,0,.33, 0,.04,.04,.04], (66, 96), (17, 9)),
        ('tom',    [45, 47], [0,0,.17,0, 0,0,0,.17, 0,0,0,0, 0,.21,.08,.08], (86, 108), (13, 10)),
        ('bell',   [68, 68, 56, 56, 67], [0,.33,.67,0, 0,.33,.67,0, 0,.33,.67,0, 0,0,.67,0], (73, 78), (7, 10))], lead_thin=0.7, lead_merge=0.6, lead_rest=4, lead_repeat=True),
    'amapiano': dict(seventh=0.6, ninth=0.2, bass_style='logdrum'),
    'armonico': dict(seventh=0.8, ninth=0.4, bass_style='walk'),
    'chiptune': dict(seventh=0.0, bass_style='rolling'),
    'commerciale_90s': dict(seventh=0.3),
    'deep': dict(seventh=1.0, ninth=0.6, bass_style='sync'),
    'disco': dict(seventh=0.8, ninth=0.2, bass_style='disco'),
    'drum_n_bass': dict(seventh=0.4, bass_style='reese'),
    'dub_techno': dict(seventh=0.9, ninth=0.2, bass_style='dubsub'),
    'dubstep': dict(seventh=0.2, bass_style='wobble'),
    'edm_2000s': dict(seventh=0.0, bass_style='offbeat', lead_thin=0.6, lead_merge=0.6, lead_rest=4, lead_repeat=True),
    'elettronico': dict(seventh=0.35),
    'funk': dict(seventh=0.9, ninth=0.3, bass_style='funk', ghost_p=0.4, ghost_vel=(18, 32)),      # ghost_p: probabilita' per posizione; ghost_vel: velocity 15-30% (scheda funk)
    'future_bass': dict(seventh=0.7, ninth=0.3, bass_style='long'),
    'hardstyle': dict(seventh=0.0, bass_style='offbeat'),
    'hip_hop': dict(seventh=0.6, ninth=0.2, bass_style='long'),
    'house_90s': dict(seventh=0.5, ninth=0.1),
    'hyperpop': dict(seventh=0.3),
    'industrial': dict(seventh=0.1, bass_style='rolling'),
    'jungle': dict(seventh=0.3, bass_style='rollacc'),
    'minimal_techno': dict(seventh=0.2, lead_keep=8, lead_rest=4, lead_repeat=True),
    'musique_concrete': dict(seventh=0.3),
    'psytrance': dict(seventh=0.0, bass_style='rollacc'),
    'r&b': dict(seventh=0.95, ninth=0.5, bass_style='long'),
    'reggae': dict(seventh=0.3, bass_style='walk'),
    'reggaeton': dict(seventh=0.3, bass_style='long'),
    'jazz': dict(seventh=0.6, ninth=0.2, bass_style='walk'),      # nei 45 brani: settima nel 42% degli accordi, nona nel 13% (trascrizioni: sottostima, per questo un po' piu' alto)
    'soul': dict(seventh=0.95, ninth=0.5, bass_style='walk'),
    'soulful_house': dict(seventh=1.0, ninth=0.7, bass_style='sync'),
    'space_disco': dict(seventh=0.9, ninth=0.3, bass_style='fretless'),
    'synthpop': dict(seventh=0.15, bass_style='arp'),
    'synthwave': dict(seventh=0.4, bass_style='octave'),
    'techno': dict(seventh=0.1, bass_style='rolling', lead_keep=8, lead_rest=4, lead_repeat=True, filter_slow=True, pan={'lead': 40, 'pad': 88, 'arp': 84, 'chords': 78}, melodic_loops=0.7, bass_pedal=0.7, bass_approach=0.3, lead_sync=True),
    'trance': dict(seventh=0.0, bass_style='offbeat', lead_thin=0.7, lead_merge=0.6, lead_rest=4, lead_repeat=True),
    'trap': dict(seventh=0.3, bass_style='long', hat_roll=0.7),      # hat_roll: probabilita' di un roll di hi-hat nelle battute adatte
    'trip_hop': dict(seventh=0.8, ninth=0.3, bass_style='dubsub'),
    'uk_garage': dict(seventh=0.5, bass_style='long'),
    'vaporwave': dict(seventh=0.9, ninth=0.5, bass_style='long'),
}
for _k, _s in GENRE_STYLE.items(): GENRES[_k].update(_s)
#   funk: slap/pop | walk: giro sulle note dell'accordo | arp: arpeggio | dubsub: sub sostenuto sulla tonica | wobble: sub sostenuto + LFO sul filtro (dubstep)
#   rollacc: 16esimi tra i kick con accento sui levare (psytrance, jungle) | fretless: 8vi con glide (space disco) | logdrum: colpi brevi con glide (amapiano) | long: 808 lungo con glide | rolling / offbeat / octave / sync / acid / reese: vedi sopra
BASS_ROOT_P = {'rollacc': 0.97, 'fretless': 0.85, 'rolling': 0.97, 'offbeat': 0.92, 'acid': 0.7, 'octave': 0.9, 'disco': 0.9, 'long': 0.85, 'reese': 0.9, 'dubsub': 0.98, 'funk': 0.8, 'wobble': 0.95, 'logdrum': 0.75}

def _bass_pc(style, hit, cpcs, rpc, root_p):
    """Nota (classe di altezza) del basso: arp = arpeggio sull'accordo (synthpop), walk = giro sulle note dell'accordo (soul, armonico)."""
    if style == 'arp': return cpcs[(0, 2, 0, 1)[hit % 4] % len(cpcs)]
    if style == 'walk': return cpcs[(0, 1, 2, 1)[hit % 4] % len(cpcs)]
    return rpc if random.random() < root_p else random.choice(cpcs[1:])

def _bass_shape(style, hit, gap, room, step=0):
    """(ottava extra, durata in step, velocity extra) per una nota di basso secondo lo stile del genere."""
    if style == 'acid':
        return (12 if random.random() < 0.2 else 0), (gap + 1 if random.random() < 0.35 else gap), (22 if random.random() < 0.3 else 0)
    if style == 'octave': return (12 if hit % 2 else 0), gap, 0
    if style == 'disco': return (12 if (hit % 2 and random.random() < 0.18) else 0), gap, 0      # ottave solo ogni tanto (12% dei salti nei 20 MIDI disco)
    if style == 'rollacc': return 0, gap, (14 if step % 4 == 2 else -16)          # 16esimi tra i kick: accento sui levare (3, 7, 11, 15)
    if style == 'long': return (12 if random.random() < 0.12 else 0), min(gap * 2, room), 0
    if style in ('reese', 'dubsub', 'wobble'): return 0, min(gap * 2, room), 0          # note lunghe e sostenute
    if style == 'logdrum': return (12 if random.random() < 0.15 else 0), (1 if random.random() < 0.7 else 2), (10 if random.random() < 0.3 else 0)   # colpi brevi
    if style == 'funk':                                             # slap/pop: ottave staccate e note fantasma
        r = random.random()
        if r < 0.25: return 12, 1, 12
        if r < 0.45: return 0, 1, -38
        return 0, gap, 0
    return 0, gap, 0


DEFAULT_TIMELINE = _parse_timeline([
    ('Intro', 8, 'kick hat'), ('Break', 8, 'kick hat pad chordsl arpl bassl'), ('Build-up', 8, 'kick hat clap bass pad chords arp roll'),
    ('Drop', 24, 'kick hat clap open perc bass pad chords arp lead fill'), ('Break 2', 8, 'kick hat pad chordsl leadl bassl'), ('Outro', 8, 'kick hat')])

BLOCK8_GENRES = ('techno', 'acid')      # generi la cui struttura varia col seed solo a blocchi da 8 battute (guida Techno: blocchi da 16/32 battute per il mix del DJ)
_BLOCK8_SIGS = set()             # riempito dopo la costruzione dei generi: firma = nomi delle sezioni (resta valida anche se l'interfaccia copia la timeline)
_BODY_VARIANT_SIGS = set()       # firma = nomi delle sezioni della timeline Techno, per le varianti di Breakdown e Build-up

def timeline_unit(tl):
    """Le sezioni si allocano a blocchi di 4 battute (8 per i generi in BLOCK8_GENRES); se la timeline ha sezioni non multiple di 4 (silenzi, eventi singoli) a battuta singola."""
    tl = tl or DEFAULT_TIMELINE
    if tuple(n for n, _b, _l in tl) in _BLOCK8_SIGS and all(b % 8 == 0 for _n, b, _l in tl if b >= 8) and all(b % 2 == 0 for _n, b, _l in tl): return 8
    return 4 if all(b % 4 == 0 for _n, b, _l in tl) else 1

LAYER_ORDER = ['kick', 'hat', 'clap', 'open', 'perc', 'bass', 'bassl', 'pad', 'chords', 'chordsl', 'arp', 'arpl', 'lead', 'leadl', 'roll', 'rolls', 'fill', 'event']

def timeline_table(timeline):
    """Righe: sezioni; colonne: battute e strati attivi (per l'anteprima nell'app)."""
    cols = [t for t in LAYER_ORDER if any(t in ls for _n, _b, ls in timeline)]
    rows, pos = [], 0
    for n, b, ls in timeline:
        rows.append({'Sezione': n, 'Battute': f"{pos + 1}-{pos + b}", **{t: ('●' if t in ls else '') for t in cols}})
        pos += b
    return rows

def timelines_to_json():
    """Le timeline attuali di tutti i generi in JSON modificabile: {genere: [[nome, battute, "strati"], ...]}."""
    data = {k: [[n, b, ' '.join(t for t in LAYER_ORDER if t in ls)] for n, b, ls in v['timeline']] for k, v in sorted(GENRES.items())}
    return json.dumps(data, ensure_ascii=False, indent=1)

def apply_timelines(data):
    """Applica timeline personalizzate (anche solo di alcuni generi). Solleva ValueError con un messaggio chiaro se qualcosa non va."""
    if not isinstance(data, dict): raise ValueError("il JSON deve essere un oggetto {genere: [[nome, battute, strati], ...]}")
    parsed = {}
    for k, rows in data.items():
        if k not in GENRES: raise ValueError(f"genere sconosciuto: {k}")
        if not isinstance(rows, list) or not rows: raise ValueError(f"{k}: serve una lista di sezioni")
        try: parsed[k] = _parse_timeline([(str(r[0]), int(r[1]), str(r[2])) for r in rows])
        except (AssertionError, IndexError, TypeError, ValueError) as e: raise ValueError(f"{k}: sezione non valida ({e})")
    for k, tl in parsed.items():
        GENRES[k]['timeline'] = tl
        GENRES[k]['bars_default'] = sum(b for _n, b, _l in tl)
    return len(parsed)

_BLOCK8_SIGS.update(tuple(n for n, _b, _l in GENRES[k]['timeline']) for k in BLOCK8_GENRES if GENRES.get(k, {}).get('timeline'))
_BODY_VARIANT_SIGS.update(tuple(n for n, _b, _l in GENRES[k]['timeline']) for k in ('techno',) if GENRES.get(k, {}).get('timeline'))

TIMELINE_FILE_MSG = ''
try:
    _tlp = Path(__file__).with_name('midi_forge_timelines.json')
    if _tlp.exists():
        TIMELINE_FILE_MSG = f"Timeline personalizzate caricate da {_tlp.name} ({apply_timelines(json.loads(_tlp.read_text(encoding='utf-8')))} generi)"
except NameError: pass
except Exception as _e: TIMELINE_FILE_MSG = f"midi_forge_timelines.json ignorato: {_e}"

def _ladder_split(tl, unit):
    """Gradini di ingresso e di uscita: le sezioni piu' corte dell'unita' in testa e in coda hanno lunghezza fissa (es. 2 battute: uno strato alla volta);
    il resto e' il corpo del brano, che varia col seed a blocchi interi. Ritorna (testa, corpo, coda)."""
    tl = list(tl); h = t = 0
    if unit > 1:
        while h < len(tl) - 1 and tl[h][1] < unit: h += 1
        while t < len(tl) - 1 - h and tl[len(tl) - 1 - t][1] < unit: t += 1
    return tl[:h], tl[h:len(tl) - t], tl[len(tl) - t:]

# Scala di ingressi: dopo kick e hi-hat (sempre i primi due) l'ordine degli altri strati cambia da un brano all'altro; l'uscita e' sempre lo specchio dell'ingresso.
_LADDER_TEMPLATES = [('perc', 'clap', 'bass', 'chords', 'pad', 'arp'), ('perc', 'bass', 'clap', 'pad', 'chords', 'arp'), ('clap', 'perc', 'bass', 'arp', 'pad', 'chords'),
                     ('perc', 'bass', 'pad', 'clap', 'arp', 'chords'), ('clap', 'bass', 'perc', 'chords', 'arp', 'pad')]

def _vary_ladder(head, tail, bars, seed):
    """Con un seed: ordine degli strati della scala e passo (2 battute, a volte 4 nei brani lunghi) variano; senza seed resta la scala della timeline."""
    if seed is None or len(head) != 8 or len(tail) != 8: return head, tail
    cum = [l for _n, _b, l in head]
    groups = [cum[0]] + [cum[i] - cum[i - 1] for i in range(1, 8)]
    key = {'perc': groups[2], 'clap': groups[3], 'bass': groups[4], 'chords': groups[5], 'pad': groups[6], 'arp': groups[7]}
    if not (cum[0] == frozenset({'kick'}) or 'kick' in groups[0]) or not all(any(t.startswith(k) for t in key[k]) for k in key if key[k]): return head, tail
    rs = random.Random(int(seed) * 17 + 3)
    order = rs.choice(_LADDER_TEMPLATES)
    step = 4 if (bars >= 160 and rs.random() < 0.3) else head[0][1]
    new_groups = [groups[0], groups[1]] + [key[k] for k in order]
    states, cur = [], frozenset()
    for g_ in new_groups:
        cur = cur | g_; states.append(cur)
    return [(head[i][0], step, states[i]) for i in range(8)], [(tail[i][0], step, states[7 - i]) for i in range(8)]

# Techno: Breakdown e Build-up cambiano da un brano all'altro (stessa funzione, strati diversi). Nel breakdown il kick esce sempre (guida Techno); nel build-up puo' tornare presto.
_BREAKDOWN_VARIANTS = [('perc', 'pad', 'leadl'), ('pad', 'arpl', 'leadl'), ('hat', 'pad', 'leadl'), ('chords', 'pad', 'leadl'), ('bassl', 'pad', 'leadl'), ('perc', 'chordsl', 'leadl')]
_BUILDUP_VARIANTS = [('hat', 'pad', 'roll'), ('hat', 'pad', 'rolls', 'perc'), ('kick', 'hat', 'pad', 'roll'), ('perc', 'pad', 'chordsl', 'rolls'), ('hat', 'perc', 'pad', 'arpl', 'roll')]

def _vary_body(tl, mid, seed):
    """Con un seed: il Breakdown e il Build-up della Techno prendono una variante di strati (solo strati presenti nella timeline, quindi rispetta quelli spenti dall'utente)."""
    allowed = set().union(*[set(l) for _n, _b, l in tl])
    rs = random.Random(int(seed) * 13 + 5)
    pick = {'Breakdown': rs.choice(_BREAKDOWN_VARIANTS), 'Build-up': rs.choice(_BUILDUP_VARIANTS)}
    out = []
    for name, b, layers in mid:
        v = frozenset(pick.get(name, ())) & allowed
        out.append((name, b, v if name in pick and v else layers))
    return out

def min_bars(g):
    tl = g.get('timeline') or DEFAULT_TIMELINE
    u = timeline_unit(tl)
    head, mid, tail = _ladder_split(tl, u)
    return sum(b for _n, b, _l in head + tail) + u * len(mid)

def compute_structure(bars, timeline=None, seed=None):
    """Distribuisce le battute sulle sezioni della timeline del genere (multipli di 4, o di 1 se la timeline ha eventi singoli). A durata di default si ottengono
    esattamente le lunghezze della timeline; con altre durate le sezioni scalano in proporzione. Con un seed le sezioni
    centrali variano (+-20% circa). Ritorna (battute, [(nome, inizio, lunghezza, strati)])."""
    tl = timeline or DEFAULT_TIMELINE
    unit = timeline_unit(tl)
    head, mid, tail = _ladder_split(tl, unit)
    if all(n.startswith('Prof ') for n, _b, _l in tl): seed = None          # struttura del profilo: lunghezze esatte, senza variazione col seed
    head, tail = _vary_ladder(head, tail, bars, seed)
    if seed is not None and tuple(n for n, _b, _l in tl) in _BODY_VARIANT_SIGS: mid = _vary_body(tl, mid, seed)
    fixed = sum(b for _n, b, _l in head + tail)
    n = len(mid)
    bars = max(fixed + unit * n, fixed + ((int(bars) - fixed) // unit) * unit)
    units = (bars - fixed) // unit
    w = [float(b) for _n, b, _l in mid]
    if seed is not None:
        rs = random.Random(int(seed) * 31 + 7)
        lo, hi = (0, n) if (head or tail) else (1, n - 1)       # con i gradini in testa e in coda variano tutte le sezioni del corpo
        for i in range(lo, hi): w[i] *= rs.uniform(0.8, 1.25)
    tot, alloc = sum(w), [1] * n
    for _ in range(units - n):
        k = max(range(n), key=lambda i: w[i] / tot * units - alloc[i])
        alloc[k] += 1
    sections, pos = [], 0
    for name, b, layers in head:
        sections.append((name, pos, b, layers)); pos += b
    for (name, _b, layers), a in zip(mid, alloc):
        sections.append((name, pos, a * unit, layers)); pos += a * unit
    for name, b, layers in tail:
        sections.append((name, pos, b, layers)); pos += b
    return bars, sections

# ================= METRI (battuta = N sedicesimi raggruppati) =================
# chiave -> ((numeratore, denominatore) MIDI, raggruppamento in sedicesimi). Il pattern a 16 step del genere viene
# "piegato" sul raggruppamento: ogni gruppo prende i 4 step di un battito del 4/4 (+ i primi step del battito dopo).
METERS = {
    '4/4':   ((4, 4),   [4, 4, 4, 4]),
    '3/4':   ((3, 4),   [4, 4, 4]),
    '5/4':   ((5, 4),   [4, 4, 4, 4, 4]),
    '5/16':  ((5, 16),  [3, 2]),
    '7/16':  ((7, 16),  [4, 3]),
    '7/8':   ((7, 8),   [4, 4, 6]),
    '9/8':   ((9, 8),   [4, 4, 4, 6]),
    '11/8':  ((11, 8),  [6, 6, 6, 4]),
    '13/8':  ((13, 8),  [6, 6, 6, 4, 4]),
    '15/8':  ((15, 8),  [6, 6, 6, 6, 6]),
    '17/8':  ((17, 8),  [6, 6, 6, 6, 10]),     # 3+3+3+3+5 (ottavi)
    '29/16': ((29, 16), [5, 6, 6, 6, 6]),
}

def plan_meter(g, bars, odd=True, seed=None):
    """Una voce per battuta: start (tick), L (sedicesimi), idx (step -> indice nel pattern a 16), gstarts, ends, sig, key.
    odd=False forza il 4/4 (usato quando si riarrangia un MIDI esistente, che e' in 4/4)."""
    keys = g.get('meter', ['4/4']) if odd else ['4/4']
    ms, sec_keys = (g.get('meter_sections') if odd else None), None
    if ms and g.get('timeline') and len(ms) == len(g['timeline']):      # metro per sezione (Hyperpop: 7/8 nel blocco 2, 3/4 nel momento pop)
        _, secs_ = compute_structure(bars, g['timeline'], seed)
        sec_keys = [ms[i] for i, (_n, _s, l_, _ls) in enumerate(secs_) for _ in range(l_)]
    q, plan, pos = TICKS_BEAT // 4, [], 0
    for b in range(bars):
        key = sec_keys[b] if sec_keys and b < len(sec_keys) else keys[b % len(keys)]
        sig, groups = METERS[key]
        idx, gstarts, ends, c = [], [], [], 0
        for gi, gs in enumerate(groups):
            gstarts.append(c)
            idx += [(gi * 4 + j) % 16 for j in range(gs)]
            c += gs; ends.append(c)
        plan.append({'start': pos, 'L': c, 'idx': idx, 'gstarts': gstarts, 'ends': ends, 'sig': sig, 'key': key})
        pos += c * q
    return plan

def uses_odd_meter(mode, submode, has_notes):
    """Metri dispari solo dove la musica e' generata: non nel Remix (extract) ne' in Faithful, che seguono le battute del MIDI originale (4/4)."""
    if mode == 'minimal': return not (submode == 'extract' and has_notes)
    return submode == 'generative'

def avg_bar_sixteenths(g, odd=True):
    ms, tl = (g.get('meter_sections') if odd else None), g.get('timeline')
    if ms and tl and len(ms) == len(tl):     # metro per sezione: media pesata sulle battute
        return sum(sum(METERS[k][1]) * b for k, (_n, b, _l) in zip(ms, tl)) / sum(b for _n, b, _l in tl)
    keys = g.get('meter', ['4/4']) if odd else ['4/4']
    return sum(sum(METERS[k][1]) for k in keys) / len(keys)

for _k, _v in GENRES.items(): _v['_name'] = _k

def legacy_name(layers, seen_drop):
    """Nome 'storico' della sezione (usato da Faithful): intro/outro = senza strati melodici."""
    if not (layers & MELODIC): return 'outro' if seen_drop else 'intro'
    if layers & {'roll', 'rolls'}: return 'build'
    if 'clap' in layers and 'kick' in layers: return 'drop'
    return 'break2' if seen_drop else 'break1'

def section_map(sections, bars):
    """Per ogni battuta: dict con sec (nome storico), idx (indice nella sezione), length, layers, prev (strati della sezione prima), label."""
    out, prev, seen = [], frozenset(), False
    block8 = tuple(n for n, _s, _l, _ls in sections) in _BLOCK8_SIGS
    for label, _s, length, layers in sections:
        sec = legacy_name(layers, seen)
        if sec == 'drop': seen = True
        ladder = block8 and length < 8                       # gradino di ingresso/uscita (una battuta o due): niente crash, pausa o fill di transizione
        for i in range(length):
            out.append({'sec': sec, 'idx': i, 'length': length, 'layers': layers, 'prev': prev, 'label': label, 'ladder': ladder})
        prev = layers
    return out[:bars]

def _fade(B, fam):
    """Ingresso morbido: uno strato che entra sale di volume in 4 battute."""
    if fam in {FAMILY[t] for t in B['prev'] if t in FAMILY}: return 1.0
    return min(1.0, 0.5 + 0.5 * (B['idx'] + 1) / min(4, B['length']))

def _structure_line(bars, timeline=None, seed=None):
    _, sections = compute_structure(bars, timeline, seed)
    return "   " + " -> ".join(f"[ {n} {l} ]" for n, _s, l, _ls in sections)

def _structure_report(bars, timeline=None, seed=None):
    _, sections = compute_structure(bars, timeline, seed)
    lines, prev = [], frozenset()
    for n, s, l, ls in sections:
        ins, outs = sorted(ls - prev), sorted(prev - ls)
        lines.append(f"   {s + 1:>3}-{s + l:<3} {n:<18} " + (f"entrano: {' '.join(ins)}" if ins else "entrano: -") + (f" | escono: {' '.join(outs)}" if outs else ""))
        prev = ls
    return lines

def is_drumless(g):
    return not (any(g['kick']) or any(g['hat']) or any(g.get('snare', [0] * 16)))

def eff_section(name, drumless):
    # generi senza batteria (ambient, drone...): intro/outro suonano pad/arp invece del solo drum
    return 'break1' if drumless and name in ('intro', 'outro') else name

def _note(ev, tick, dur, pitch, vel, ch):
    pitch = max(0, min(127, int(pitch)))
    ev.append({'tick': int(tick), 'type': 'on', 'pitch': pitch, 'vel': max(1, min(127, int(vel))), 'channel': ch})
    ev.append({'tick': int(tick + max(1, int(dur))), 'type': 'off', 'pitch': pitch, 'vel': 0, 'channel': ch})

def _question(motif, n):
    """Frase 'domanda': l'ultima nota resta lontana dalla tonica."""
    q = list(motif); idx = [i for i, v in enumerate(q) if v is not None]
    if idx and q[idx[-1]] == 0: q[idx[-1]] = random.choice([2, 4]) % n
    return q

def _answer(motif):
    """Frase 'risposta': contorno discendente nella seconda meta' e chiusura sulla tonica."""
    a = list(motif); idx = [i for i, v in enumerate(a) if v is not None]
    if idx:
        for i in idx[len(idx) // 2:]: a[i] = max(0, a[i] - random.choice([1, 2]))
        a[idx[-1]] = 0
    return a

# ================= CORPUS DI MOTIVI PER I GENERI DA CLUB (corpus_club_melodies.txt) =================
CORPUS_TEXT = """
# corpus_club_melodies.txt — versione 2
# Formato: genre,id,bpm,meter,key,mode,pattern
# pattern: grado.ottava:durata (durata in sedicesimi); r = pausa
# Ogni pattern = 2 battute 4/4 (somma durate = 32 sedicesimi)
# NOTA: composizioni originali stilisticamente informate, NON trascrizioni di brani esistenti.
genre,id,bpm,meter,key,mode,pattern
Techno,T01,132,4/4,Am,minor,1.3:2 1.3:2 1.3:2 1.3:2 5.3:2 5.3:2 1.3:2 1.3:2 1.3:2 1.3:2 3.3:2 3.3:2 5.3:2 5.3:2 1.3:2 1.3:2
Techno,T02,132,4/4,Am,minor,1.3:4 5.3:4 1.3:4 5.3:4 1.3:2 1.3:2 3.3:2 3.3:2 5.3:2 5.3:2 1.3:2 1.3:2
Techno,T03,132,4/4,Em,minor,1.3:1 1.3:1 1.3:1 1.3:1 5.3:1 5.3:1 5.3:1 5.3:1 1.3:1 1.3:1 1.3:1 1.3:1 3.3:1 3.3:1 3.3:1 3.3:1 5.3:1 5.3:1 5.3:1 5.3:1 1.3:1 1.3:1 1.3:1 1.3:1 3.3:1 3.3:1 5.3:1 5.3:1 1.3:1 1.3:1 1.3:1 1.3:1
Techno,T04,132,4/4,Gm,dorian,1.3:4 3.3:4 5.3:4 6.3:4 1.3:8 6.3:8
Techno,T05,132,4/4,Dm,minor,1.3:2 1.3:2 3.3:2 3.3:2 5.3:2 5.3:2 1.3:2 1.3:2 3.3:1 3.3:1 5.3:1 5.3:1 6.3:1 6.3:1 5.3:1 5.3:1 1.3:2 3.3:2 5.3:2 1.3:2
Techno,T06,132,4/4,Am,minor,1.3:2 1.3:2 1.3:2 1.3:2 5.3:2 5.3:2 1.3:2 1.3:2 3.3:4 5.3:4 1.3:2 3.3:2 5.3:2 1.3:2
Techno,T07,132,4/4,Em,minor,1.3:1 1.3:1 3.3:1 3.3:1 5.3:1 5.3:1 1.3:1 1.3:1 1.3:1 1.3:1 3.3:1 3.3:1 5.3:1 5.3:1 1.3:1 1.3:1 1.3:2 5.3:2 3.3:2 1.3:2 5.3:2 3.3:2 1.3:2 1.3:2
Techno,T08,132,4/4,Am,minor,1.3:1 1.3:1 1.3:1 1.3:1 1.3:1 1.3:1 3.3:1 3.3:1 5.3:1 5.3:1 5.3:1 5.3:1 1.3:1 1.3:1 1.3:1 1.3:1 1.3:1 1.3:1 3.3:1 3.3:1 5.3:1 5.3:1 1.3:1 1.3:1 3.3:1 5.3:1 3.3:1 1.3:1 5.3:1 3.3:1 1.3:1 1.3:1
Techno,T09,132,4/4,Gm,minor,1.3:4 5.3:4 1.3:4 5.3:4 1.3:2 3.3:2 5.3:2 1.3:2 1.3:1 1.3:1 3.3:1 3.3:1 5.3:1 5.3:1 1.3:1 1.3:1
Techno,T10,132,4/4,Dm,dorian,1.3:2 3.3:2 5.3:2 6.3:2 5.3:2 3.3:2 2.3:2 1.3:2 1.3:4 5.3:4 3.3:4 1.3:4
House,H01,124,4/4,Cmaj,major,1.4:2 3.4:2 5.4:2 3.4:2 1.4:2 3.4:2 5.4:2 6.4:2 5.4:2 3.4:2 2.4:2 3.4:2 1.4:2 3.4:2 5.4:2 1.4:2
House,H02,124,4/4,Fmaj,major,1.4:4 5.4:4 6.4:4 5.4:4 1.4:2 3.4:2 5.4:2 3.4:2 1.4:2 5.4:2 6.4:2 1.4:2
House,H03,124,4/4,Am,minor,1.4:2 1.4:2 3.4:2 3.4:2 5.4:2 5.4:2 6.4:2 6.4:2 5.4:1 5.4:1 3.4:1 3.4:1 2.4:1 2.4:1 1.4:1 1.4:1 1.4:2 3.4:2 5.4:2 1.4:2
House,H04,124,4/4,Gmaj,major,1.4:1 1.4:1 3.4:1 3.4:1 5.4:1 5.4:1 6.4:1 6.4:1 5.4:1 5.4:1 3.4:1 3.4:1 2.4:1 2.4:1 1.4:1 1.4:1 1.4:1 1.4:1 3.4:1 3.4:1 5.4:1 5.4:1 6.4:1 6.4:1 1.5:1 6.4:1 5.4:1 3.4:1 2.4:1 3.4:1 1.4:1 1.4:1
House,H05,124,4/4,Dm,minor,1.4:8 5.4:8 3.4:4 5.4:4 6.4:4 1.4:4
House,H06,124,4/4,Cmaj,major,1.4:4 3.4:4 5.4:4 6.4:4 5.4:2 3.4:2 2.4:2 1.4:2 1.4:1 3.4:1 5.4:1 6.4:1 5.4:1 3.4:1 2.4:1 1.4:1
House,H07,124,4/4,Fmaj,major,1.4:2 1.4:2 5.4:2 5.4:2 6.4:2 6.4:2 5.4:2 5.4:2 3.4:2 3.4:2 2.4:2 2.4:2 1.4:2 3.4:2 5.4:2 1.4:2
House,H08,124,4/4,Am,dorian,1.4:2 3.4:2 5.4:2 6.4:2 5.4:2 3.4:2 2.4:2 1.4:2 1.4:4 5.4:4 3.4:4 1.4:4
House,H09,124,4/4,Gmaj,major,1.4:1 1.4:1 3.4:1 3.4:1 5.4:1 5.4:1 3.4:1 3.4:1 1.4:1 1.4:1 3.4:1 3.4:1 5.4:1 5.4:1 6.4:1 6.4:1 5.4:1 5.4:1 3.4:1 3.4:1 2.4:1 2.4:1 3.4:1 3.4:1 1.4:1 1.4:1 3.4:1 3.4:1 5.4:1 5.4:1 1.4:1 1.4:1
House,H10,124,4/4,Cmaj,major,1.4:4 5.4:4 6.4:4 5.4:4 1.4:8 5.4:8
House,H11,128,4/4,Cmaj,major,6.4:2 6.4:2 6.4:2 6.4:2 6.4:2 6.4:2 6.4:2 6.4:2 1.5:2 1.5:2 1.5:2 1.5:2 1.5:2 1.5:2 1.5:2 1.5:2
House,H12,128,4/4,Gmaj,major,5.4:2 5.4:2 5.4:2 5.4:2 5.4:2 5.4:2 5.4:2 5.4:2 3.4:2 3.4:2 3.4:2 3.4:2 3.4:2 3.4:2 3.4:2 3.4:2
House,H13,128,4/4,Cmaj,major,1.4:2 1.5:2 1.4:2 1.5:2 1.4:2 1.5:2 1.4:2 1.5:2 5.4:2 5.5:2 5.4:2 5.5:2 5.4:2 5.5:2 5.4:2 5.5:2
House,H14,128,4/4,Fmaj,major,1.4:1 3.4:1 5.4:1 1.4:1 3.4:1 5.4:1 1.4:1 3.4:1 5.4:1 1.4:1 3.4:1 5.4:1 1.4:1 3.4:1 5.4:1 1.4:1 6.4:1 1.5:1 3.5:1 6.4:1 1.5:1 3.5:1 6.4:1 1.5:1 3.5:1 6.4:1 1.5:1 3.5:1 6.4:1 1.5:1 3.5:1 6.4:1
Tech House,TH01,126,4/4,Fm,minor,1.3:2 1.3:2 1.3:2 5.3:2 1.3:2 1.3:2 1.3:2 6.3:2 1.3:2 1.3:2 1.3:2 5.3:2 3.3:2 3.3:2 1.3:2 1.3:2
Tech House,TH02,126,4/4,Cm,minor,1.3:4 5.3:4 1.3:4 5.3:4 1.3:2 1.3:2 3.3:2 3.3:2 5.3:2 5.3:2 1.3:2 1.3:2
Tech House,TH03,126,4/4,Gm,minor,1.3:2 1.3:2 3.3:2 3.3:2 5.3:2 5.3:2 6.3:2 6.3:2 5.3:1 5.3:1 3.3:1 3.3:1 2.3:1 2.3:1 1.3:1 1.3:1 1.3:2 5.3:2 3.3:2 1.3:2
Tech House,TH04,126,4/4,Fm,dorian,1.3:1 1.3:1 3.3:1 3.3:1 5.3:1 5.3:1 6.3:1 6.3:1 5.3:1 5.3:1 3.3:1 3.3:1 2.3:1 2.3:1 1.3:1 1.3:1 1.3:1 1.3:1 3.3:1 3.3:1 5.3:1 5.3:1 6.3:1 6.3:1 1.4:1 6.3:1 5.3:1 3.3:1 2.3:1 3.3:1 1.3:1 1.3:1
Tech House,TH05,126,4/4,Cm,minor,1.3:8 5.3:8 3.3:4 5.3:4 6.3:4 1.3:4
Tech House,TH06,126,4/4,Gm,minor,1.3:4 3.3:4 5.3:4 6.3:4 5.3:2 3.3:2 2.3:2 1.3:2 1.3:1 3.3:1 5.3:1 6.3:1 5.3:1 3.3:1 2.3:1 1.3:1
Tech House,TH07,126,4/4,Fm,minor,1.3:2 1.3:2 5.3:2 5.3:2 6.3:2 6.3:2 5.3:2 5.3:2 3.3:2 3.3:2 2.3:2 2.3:2 1.3:2 3.3:2 5.3:2 1.3:2
Tech House,TH08,126,4/4,Cm,dorian,1.3:2 3.3:2 5.3:2 6.3:2 5.3:2 3.3:2 2.3:2 1.3:2 1.3:4 5.3:4 3.3:4 1.3:4
Tech House,TH09,126,4/4,Gm,minor,1.3:1 1.3:1 3.3:1 3.3:1 5.3:1 5.3:1 3.3:1 3.3:1 1.3:1 1.3:1 3.3:1 3.3:1 5.3:1 5.3:1 6.3:1 6.3:1 5.3:1 5.3:1 3.3:1 3.3:1 2.3:1 2.3:1 3.3:1 3.3:1 1.3:1 1.3:1 3.3:1 3.3:1 5.3:1 5.3:1 1.3:1 1.3:1
Tech House,TH10,126,4/4,Fm,minor,1.3:4 5.3:4 6.3:4 5.3:4 1.3:8 5.3:8
Deep House,DH01,122,4/4,Dm,dorian,1.4:2 3.4:2 5.4:2 6.4:2 5.4:2 3.4:2 2.4:2 3.4:2 1.4:2 3.4:2 5.4:2 6.4:2 5.4:2 3.4:2 2.4:2 1.4:2
Deep House,DH02,122,4/4,Gm,dorian,1.4:4 3.4:4 5.4:4 6.4:4 1.4:2 3.4:2 5.4:2 3.4:2 1.4:2 5.4:2 6.4:2 1.4:2
Deep House,DH03,122,4/4,Am,minor,1.4:2 1.4:2 3.4:2 3.4:2 5.4:2 5.4:2 6.4:2 6.4:2 5.4:1 5.4:1 3.4:1 3.4:1 2.4:1 2.4:1 1.4:1 1.4:1 1.4:2 3.4:2 5.4:2 1.4:2
Deep House,DH04,122,4/4,Cm,dorian,1.4:1 1.4:1 3.4:1 3.4:1 5.4:1 5.4:1 6.4:1 6.4:1 5.4:1 5.4:1 3.4:1 3.4:1 2.4:1 2.4:1 1.4:1 1.4:1 1.4:1 1.4:1 3.4:1 3.4:1 5.4:1 5.4:1 6.4:1 6.4:1 1.5:1 6.4:1 5.4:1 3.4:1 2.4:1 3.4:1 1.4:1 1.4:1
Deep House,DH05,122,4/4,Dm,dorian,1.4:8 5.4:8 3.4:4 5.4:4 6.4:4 1.4:4
Deep House,DH06,122,4/4,Gm,minor,1.4:4 3.4:4 5.4:4 6.4:4 5.4:2 3.4:2 2.4:2 1.4:2 1.4:1 3.4:1 5.4:1 6.4:1 5.4:1 3.4:1 2.4:1 1.4:1
Deep House,DH07,122,4/4,Am,dorian,1.4:2 1.4:2 5.4:2 5.4:2 6.4:2 6.4:2 5.4:2 5.4:2 3.4:2 3.4:2 2.4:2 2.4:2 1.4:2 3.4:2 5.4:2 1.4:2
Deep House,DH08,122,4/4,Cm,minor,1.4:2 3.4:2 5.4:2 6.4:2 5.4:2 3.4:2 2.4:2 1.4:2 1.4:4 5.4:4 3.4:4 1.4:4
Deep House,DH09,122,4/4,Dm,minor,1.4:1 1.4:1 3.4:1 3.4:1 5.4:1 5.4:1 3.4:1 3.4:1 1.4:1 1.4:1 3.4:1 3.4:1 5.4:1 5.4:1 6.4:1 6.4:1 5.4:1 5.4:1 3.4:1 3.4:1 2.4:1 2.4:1 3.4:1 3.4:1 1.4:1 1.4:1 3.4:1 3.4:1 5.4:1 5.4:1 1.4:1 1.4:1
Deep House,DH10,122,4/4,Gm,dorian,1.4:4 5.4:4 6.4:4 5.4:4 1.4:8 5.4:8
Trance,TR01,138,4/4,Em,minor,1.4:2 5.4:2 6.4:2 5.4:2 1.4:2 5.4:2 6.4:2 5.4:2 3.4:2 5.4:2 6.4:2 5.4:2 1.4:2 5.4:2 6.4:2 1.5:2
Trance,TR02,138,4/4,Am,minor,1.4:4 5.4:4 6.4:4 5.4:4 1.4:2 3.4:2 5.4:2 3.4:2 1.4:2 5.4:2 6.4:2 1.4:2
Trance,TR03,138,4/4,Bm,minor,1.4:2 1.4:2 3.4:2 3.4:2 5.4:2 5.4:2 6.4:2 6.4:2 5.4:1 5.4:1 3.4:1 3.4:1 2.4:1 2.4:1 1.4:1 1.4:1 1.4:2 3.4:2 5.4:2 1.4:2
Trance,TR04,138,4/4,F#m,minor,1.4:1 1.4:1 3.4:1 3.4:1 5.4:1 5.4:1 6.4:1 6.4:1 5.4:1 5.4:1 3.4:1 3.4:1 2.4:1 2.4:1 1.4:1 1.4:1 1.4:1 1.4:1 3.4:1 3.4:1 5.4:1 5.4:1 6.4:1 6.4:1 1.5:1 6.4:1 5.4:1 3.4:1 2.4:1 3.4:1 1.4:1 1.4:1
Trance,TR05,138,4/4,Em,minor,1.4:8 5.4:8 3.4:4 5.4:4 6.4:4 1.4:4
Trance,TR06,138,4/4,Am,minor,1.4:4 3.4:4 5.4:4 6.4:4 5.4:2 3.4:2 2.4:2 1.4:2 1.4:1 3.4:1 5.4:1 6.4:1 5.4:1 3.4:1 2.4:1 1.4:1
Trance,TR07,138,4/4,Bm,minor,1.4:2 1.4:2 5.4:2 5.4:2 6.4:2 6.4:2 5.4:2 5.4:2 3.4:2 3.4:2 2.4:2 2.4:2 1.4:2 3.4:2 5.4:2 1.4:2
Trance,TR08,138,4/4,F#m,minor,1.4:2 3.4:2 5.4:2 6.4:2 5.4:2 3.4:2 2.4:2 1.4:2 1.4:4 5.4:4 3.4:4 1.4:4
Trance,TR09,138,4/4,Em,minor,1.4:1 1.4:1 3.4:1 3.4:1 5.4:1 5.4:1 3.4:1 3.4:1 1.4:1 1.4:1 3.4:1 3.4:1 5.4:1 5.4:1 6.4:1 6.4:1 5.4:1 5.4:1 3.4:1 3.4:1 2.4:1 2.4:1 3.4:1 3.4:1 1.4:1 1.4:1 3.4:1 3.4:1 5.4:1 5.4:1 1.4:1 1.4:1
Trance,TR10,138,4/4,Am,minor,1.4:4 5.4:4 6.4:4 5.4:4 1.4:8 5.4:8
Trance,TR11,138,4/4,Am,minor,6.4:2 6.4:2 6.4:2 6.4:2 6.4:2 6.4:2 6.4:2 6.4:2 1.5:2 1.5:2 1.5:2 1.5:2 1.5:2 1.5:2 1.5:2 1.5:2
Trance,TR12,138,4/4,Em,minor,5.4:2 5.4:2 5.4:2 5.4:2 5.4:2 5.4:2 5.4:2 5.4:2 3.4:2 3.4:2 3.4:2 3.4:2 3.4:2 3.4:2 3.4:2 3.4:2
Trance,TR13,138,4/4,Am,minor,1.4:2 1.5:2 1.4:2 1.5:2 1.4:2 1.5:2 1.4:2 1.5:2 5.4:2 5.5:2 5.4:2 5.5:2 5.4:2 5.5:2 5.4:2 5.5:2
Trance,TR14,138,4/4,Dm,minor,1.4:1 3.4:1 5.4:1 1.4:1 3.4:1 5.4:1 1.4:1 3.4:1 5.4:1 1.4:1 3.4:1 5.4:1 1.4:1 3.4:1 5.4:1 1.4:1 6.4:1 1.5:1 3.5:1 6.4:1 1.5:1 3.5:1 6.4:1 1.5:1 3.5:1 6.4:1 1.5:1 3.5:1 6.4:1 1.5:1 3.5:1 6.4:1
Electro,E01,128,4/4,Gm,minor,1.3:2 1.3:2 5.3:2 1.3:2 1.3:2 6.3:2 5.3:2 1.3:2 1.3:2 1.3:2 5.3:2 1.3:2 3.3:2 5.3:2 1.3:2 1.3:2
Electro,E02,128,4/4,Cm,minor,1.3:4 5.3:4 1.3:4 5.3:4 1.3:2 1.3:2 3.3:2 3.3:2 5.3:2 5.3:2 1.3:2 1.3:2
Electro,E03,128,4/4,Dm,minor,1.3:2 1.3:2 3.3:2 3.3:2 5.3:2 5.3:2 6.3:2 6.3:2 5.3:1 5.3:1 3.3:1 3.3:1 2.3:1 2.3:1 1.3:1 1.3:1 1.3:2 5.3:2 3.3:2 1.3:2
Electro,E04,128,4/4,Em,minor,1.3:1 1.3:1 3.3:1 3.3:1 5.3:1 5.3:1 6.3:1 6.3:1 5.3:1 5.3:1 3.3:1 3.3:1 2.3:1 2.3:1 1.3:1 1.3:1 1.3:1 1.3:1 3.3:1 3.3:1 5.3:1 5.3:1 6.3:1 6.3:1 1.4:1 6.3:1 5.3:1 3.3:1 2.3:1 3.3:1 1.3:1 1.3:1
Electro,E05,128,4/4,Gm,minor,1.3:8 5.3:8 3.3:4 5.3:4 6.3:4 1.3:4
Electro,E06,128,4/4,Cm,minor,1.3:4 3.3:4 5.3:4 6.3:4 5.3:2 3.3:2 2.3:2 1.3:2 1.3:1 3.3:1 5.3:1 6.3:1 5.3:1 3.3:1 2.3:1 1.3:1
Electro,E07,128,4/4,Dm,minor,1.3:2 1.3:2 5.3:2 5.3:2 6.3:2 6.3:2 5.3:2 5.3:2 3.3:2 3.3:2 2.3:2 2.3:2 1.3:2 3.3:2 5.3:2 1.3:2
Electro,E08,128,4/4,Em,minor,1.3:2 3.3:2 5.3:2 6.3:2 5.3:2 3.3:2 2.3:2 1.3:2 1.3:4 5.3:4 3.3:4 1.3:4
Electro,E09,128,4/4,Gm,minor,1.3:1 1.3:1 3.3:1 3.3:1 5.3:1 5.3:1 3.3:1 3.3:1 1.3:1 1.3:1 3.3:1 3.3:1 5.3:1 5.3:1 6.3:1 6.3:1 5.3:1 5.3:1 3.3:1 3.3:1 2.3:1 2.3:1 3.3:1 3.3:1 1.3:1 1.3:1 3.3:1 3.3:1 5.3:1 5.3:1 1.3:1 1.3:1
Electro,E10,128,4/4,Cm,minor,1.3:4 5.3:4 6.3:4 5.3:4 1.3:8 5.3:8
"""

def _parse_corpus(text):
    """{genere: [motivo]} con motivo = [(step, grado_0based, ottava_relativa, durata_in_sedicesimi)]; solo 4/4, 2 battute (32 sedicesimi)."""
    out = {}
    for ln in text.splitlines():
        ln = ln.strip()
        if not ln or ln.startswith('#') or ln.startswith('genre,'): continue
        p = ln.split(',', 6)
        if len(p) < 7 or p[3].strip() != '4/4': continue
        notes, pos = [], 0
        try:
            for t in p[6].split():
                a, d = t.rsplit(':', 1); d = int(d)
                if a != 'r':
                    g_, o_ = a.split('.'); notes.append((pos, int(g_), int(o_), d))
                pos += d
        except Exception: continue
        if pos != 32 or not notes: continue
        base_oct = Counter(o for _, _, o, _ in notes).most_common(1)[0][0]       # l'ottava piu' usata del motivo fa da riferimento
        out.setdefault(p[0].strip(), []).append([(s_, g_ - 1, o_ - base_oct, d) for s_, g_, o_, d in notes])
    return out

CORPUS = _parse_corpus(CORPUS_TEXT)
CORPUS_FILE_MSG = ''
try:
    _cp = Path(__file__).with_name('corpus_club_melodies.txt')   # facoltativo: un corpus aggiornato accanto allo script sostituisce quello interno
    if _cp.exists():
        _c2 = _parse_corpus(_cp.read_text(encoding='utf-8'))
        if _c2: CORPUS = _c2; CORPUS_FILE_MSG = f"Corpus melodie caricato da {_cp.name} ({sum(len(v) for v in _c2.values())} motivi)"
except Exception as _e: CORPUS_FILE_MSG = f"corpus_club_melodies.txt ignorato: {_e}"

_CORPUS_FAMILY = {'techno': 'Techno', 'minimal_techno': 'Techno', 'industrial': 'Techno', 'underground': 'Tech House', 'minimal': 'Tech House',
                  'house_90s': 'House', 'commerciale_90s': 'House', 'afro_house': 'House', 'deep': 'Deep House', 'dub_techno': 'Deep House',
                  'soulful_house': 'Deep House', 'uk_garage': 'Deep House', 'trance': 'Trance', 'psytrance': 'Trance', 'edm_2000s': 'Trance',
                  'elettronico': 'Electro', 'acid': 'Electro', 'synthwave': 'Electro', 'space_disco': 'Electro'}

LEAD_THIN_MIN_JUMP = 3       # si assorbono solo le note dei sedicesimi deboli che distano almeno 3 gradi dalla precedente (provato: cosi' la densita' cala senza aumentare i salti)

def _corpus_bar(g, bar, n, ct, st):
    """Una battuta di melodia dal corpus: a ogni frase (4 battute) si scelgono due motivi (il secondo spesso e' il primo ripetuto);
    sui tempi forti la nota si sposta sulla nota dell'accordo piu' vicina. Ritorna [(step, grado_assoluto, durata)] oppure None."""
    pats = CORPUS.get(_CORPUS_FAMILY.get(g.get('_name')))
    if not pats: return None
    if bar % 4 == 0 or 'p1' not in st:
        if g.get('lead_repeat') and (bar // 4) % 2 == 1 and 'p1' in st: pass                     # frase dispari: tornano i motivi della frase precedente (A A')
        else: st['p1'] = random.choice(pats); st['p2'] = st['p1'] if random.random() < 0.4 else random.choice(pats)
    pat, off = (st['p1'] if bar % 4 < 2 else st['p2']), 16 * (bar % 2)
    cts = [k for k in range(-n, 2 * n + 1) if k % n in ct]
    out = []
    for s_, deg, octv, du in pat:
        if not off <= s_ < off + 16: continue
        dg = deg + n * octv
        if (s_ - off) % 4 == 0 and dg % n not in ct: dg = min(cts, key=lambda c: (abs(c - dg), c))
        out.append((s_ - off, dg, du))
    # Respiro e note lunghe (scheda Trance/Afro House: il lead e' la voce che emerge, non un flusso di sedicesimi; MIDI Notebin: 3-4 note per battuta, con pause, motivo che ritorna).
    # Le trasformazioni usano un generatore deterministico legato al motivo e alla posizione, cosi' lo stesso motivo ritorna con la stessa forma e non consumano numeri casuali.
    thin, pm, pr = g.get('lead_thin', 0), g.get('lead_merge', 0), g.get('lead_rest', 0)
    if (thin or pm) and out:
        rz = random.Random(zlib.crc32(repr((pat, off)).encode()))
        mg = [list(out[0])]
        for s_, dg, du in out[1:]:
            l = mg[-1]
            absorb = thin and s_ % 2 == 1 and l[0] + l[2] == s_ and l[2] + du <= 8 and rz.random() < thin and abs(dg - l[1]) >= LEAD_THIN_MIN_JUMP     # sedicesimo debole: la nota precedente si allunga
            same = pm and l[1] == dg and l[0] + l[2] == s_ and l[2] + du <= 8 and rz.random() < pm                # nota ripetuta: si lega
            if absorb or same: l[2] += du
            else: mg.append([s_, dg, du])
        out = [tuple(x) for x in mg]
    lk = g.get('lead_keep', 0)
    if lk and out:
        # Lead ipnotico (guida Techno: monofonico e rado, 4-8 note in 4 battute; MIDI Notebin: 1,8 note per battuta, linea che si muove poco): restano le note sui tempi principali,
        # ognuna si avvicina alla precedente scegliendo la nota d'accordo piu' vicina, e dura fino alla successiva (al massimo meta' battuta).
        kept, prev = [x for x in out if x[0] % lk == 0], st.get('lk_prev')
        rz2 = random.Random(zlib.crc32(repr((pat, off, 'k')).encode())); res = []
        for s_, dg, du in kept:
            if prev is not None and abs(dg - prev) > 2 and rz2.random() < 0.7: dg = min(cts, key=lambda c: (abs(c - prev), c))
            res.append((s_, dg)); prev = dg
        st['lk_prev'] = prev
        out = [(s_, dg, min(8, (res[k + 1][0] if k + 1 < len(res) else 16) - s_)) for k, (s_, dg) in enumerate(res)]
    if g.get('lead_sync') and out:
        # il lead e il basso/accordi respirano insieme: nella battuta in cui l'accordo cambia una nota lunga, nella battuta prima una pausa a fine frase
        if st.get('chg_in'): out = [(0, out[0][1], 12)]
        elif st.get('chg_next'): out = [(s_, dg, min(du, 12 - s_)) for s_, dg, du in out if s_ < 12]
    if pr and bar % 2 == 1:
        cut = 16 - (pr if bar % 4 == 3 else pr // 2)        # pausa a fine frase (4 battute) e piu' breve a fine di ogni coppia di battute
        out = [(s_, dg, min(du, cut - s_)) for s_, dg, du in out if s_ < cut]
    return out

def _mel_template(k=16):
    """Contorno di una frase: passi per grado (prevalentemente a gradi congiunti, ogni tanto un salto di terza)."""
    out, sign = [], random.choice([-1, 1])
    for _ in range(k):
        if random.random() > 0.65: sign = -sign          # inerzia: il 65% delle volte prosegue nella stessa direzione
        out.append(sign * random.choices([0, 1, 2], weights=[1, 7, 2])[0])
    return out

MOTIF_REPLAY = {0}       # varianti di battuta che riusano il motivo realizzato (0 = battuta di motivo; con 1 e 2 il recupero dei salti ampi scende di circa 7 punti)
MOTIF_PHRASE_REUSE = True      # la frase dispari riparte dal motivo della precedente

# Gradi "attivi" (2, 4, 6, 7) e loro risoluzione sul grado inattivo piu' vicino (Goetschius, Exercises in Melody-Writing, par. 4-6)
_ACTIVE_RES = {6: 1, 5: -1, 3: -1, 1: -1}

def _melody_bar(positions, strong, ct, root_deg, n, st, variant):
    """Melodia di una battuta che segue l'accordo. Regole (Goetschius): gradi congiunti; sui tempi forti una nota dell'accordo; dopo un salto
    ampio si torna per grado congiunto in senso opposto (par. 26); i gradi attivi (2, 4, 6, 7) si risolvono sul grado inattivo vicino (par. 4);
    la frase comincia su una nota della triade di tonica e chiude sulla tonica (cadenza, par. 8). Il motivo si ripete nella battuta dopo
    (adattato all'accordo), poi variato. positions = step con una nota; strong = step forti; ct = gradi dell'accordo (mod n);
    st = stato fra le battute; variant 0 motivo, 1 variazione, 2 chiusura."""
    lo, hi = 0, n + 1
    cts = [k for k in range(lo, hi + 1) if k % n in ct] or [0]
    tonic = [k for k in cts if k % n in (0, 2, 4)] or cts          # note della triade di tonica contenute nell'accordo
    near = lambda x, pool=cts: min(pool, key=lambda c: (abs(c - x), c))
    first_of_phrase = st.get('phrase_start', False)
    tpl = st.get('tpl') or _mel_template()
    if st.get('real') and not first_of_phrase and variant in MOTIF_REPLAY: tpl = st['real']        # il motivo gia' realizzato nella frase ritorna riconoscibile (stessi passi), adattato all'accordo (DeSantis, Variazione 1-3)
    if variant == 1: tpl = [-t if random.random() < 0.3 else t for t in tpl]
    elif variant == 2: tpl = list(reversed(tpl))
    prev_end = st.get('cur')
    cur = near(prev_end if prev_end is not None else n // 2)
    mv = st.get('mv', 0)
    out = {}
    for i, s_ in enumerate(positions):
        step = tpl[i % len(tpl)]
        if i > 0 and abs(mv) > 2: step = -1 if mv > 0 else 1                            # dopo un salto ampio: grado congiunto opposto
        elif i > 0 and n >= 7 and (cur % n) in _ACTIVE_RES and random.random() < 0.75: step = _ACTIVE_RES[cur % n]   # risoluzione
        x = max(lo, min(hi, cur + step))
        if s_ in strong or i == 0: x = near(x)
        if i == 0 and first_of_phrase: x = near(x, tonic)                                    # la frase parte da una nota di tonica
        mv, cur = x - (prev_end if (i == 0 and prev_end is not None) else cur), x      # il salto fra una battuta e l'altra conta
        out[s_] = cur
    pl = list(positions)
    for i in range(1, len(pl) - 1):          # una nota estranea all'accordo e' ammessa solo come nota di passaggio o di volta (par. 25-28): raggiunta e lasciata per grado
        x, a_, b_ = out[pl[i]], out[pl[i - 1]], out[pl[i + 1]]
        if x % n not in ct and not (abs(x - a_) <= 1 and abs(b_ - x) <= 1): out[pl[i]] = near(x)
    st['phrase_start'] = False
    if variant == 2 and positions:
        fin = near(cur, tonic)
        out[positions[-1]] = cur = fin
        if len(positions) > 1:                                                              # penultima nota: dominante, a un grado dalla finale
            cand = [fin - 1, fin + 1]
            dom = [c for c in cand if lo <= c <= hi and c % n in (4, 6, 1)]
            if positions[-2] not in strong: out[positions[-2]] = (dom or [c for c in cand if lo <= c <= hi] or [fin])[0]
    if first_of_phrase and len(positions) > 1:                                              # motivo realizzato dalla prima battuta della frase: passi tra note successive
        seq = [out[s_] for s_ in positions]; st['real'] = [0] + [seq[i] - seq[i - 1] for i in range(1, len(seq))]
    st['cur'], st['mv'] = cur, mv
    return out

def _thin(motif, p=0.25):
    return [None if (v is not None and random.random() < p) else v for v in motif]

def _trip_motif(n, count):
    """Motivo in terzine (Hardstyle): arpeggio minore su e giu' (es. La-Sol-Mi-Do-Mi-Sol), 6 note (terzine di quarti) o 12 (terzine di ottavi)."""
    tpl = random.choice([[0, 6, 4, 2, 4, 6], [0, 2, 4, 6, 4, 2], [4, 2, 0, 2, 4, 6], [0, 4, 2, 6, 4, 2], [6, 4, 2, 0, 2, 4]])
    if count == 12: tpl = tpl + [x + random.choice([0, 1, 2]) for x in tpl]
    return tpl

HUMAN_TICKS = {'hip_hop': 10, 'r&b': 10, 'soul': 10, 'jazz': 12, 'funk': 8, 'reggae': 12, 'trip_hop': 12, 'vaporwave': 12, 'jungle': 6, 'disco': 6, 'afro_house': 6, 'amapiano': 6,
               'soulful_house': 6, 'space_disco': 5, 'uk_garage': 6, 'deep': 5, 'house_90s': 5, 'armonico': 6, 'synthwave': 3, 'dub_techno': 4}
for _k, _v in HUMAN_TICKS.items(): GENRES[_k]['human'] = _v

def _humanize(tracks, amount, seed):
    """Micro-timing (+-amount tick; kick e crash restano sulla griglia, snare/clap solo 1/3) e velocity (+-5) sulle tracce generate.
    Le tracce originali del MIDI (Faithful) non si toccano."""
    rs = random.Random(int(seed) * 29 + 3)
    for k, evs in tracks.items():
        if k == 'drum_kick' or k == 'drum_fx' or k.startswith('instrument'): continue
        evs.sort(key=lambda e: (e['tick'], e['type'] != 'off'))
        open_ = {}
        for e in evs:
            fixed = e['pitch'] in (36, 49, 57, 119) and (k.startswith('drum'))
            amt = amount // 3 if (k.startswith('drum') and e['pitch'] in (37, 38, 39)) else amount
            if e['type'] == 'on':
                d = 0 if fixed else max(rs.randint(-amt, amt), -e['tick'])
                open_.setdefault(e['pitch'], []).append(d); e['tick'] += d
                e['vel'] = max(1, min(127, e['vel'] + (0 if fixed else rs.randint(-5, 5))))
            else:
                st_ = open_.get(e['pitch']); e['tick'] = max(0, e['tick'] + (st_.pop(0) if st_ else 0))
        evs.sort(key=lambda e: (e['tick'], e['type'] != 'off'))

def _free_time(tracks, amount):
    """Niente quantizzazione (Musique Concrete): ogni nota delle tracce non-drum si sposta di +-amount tick, insieme al suo note-off."""
    rs = random.Random(12345 + len(tracks))
    for k, evs in tracks.items():
        if k.startswith('drum'): continue
        evs.sort(key=lambda e: (e['tick'], e['type'] != 'off'))
        open_ = {}
        for e in evs:
            if e['type'] == 'on':
                d = max(rs.randint(-amount, amount), -e['tick']); open_.setdefault(e['pitch'], []).append(d); e['tick'] += d
            else:
                st_ = open_.get(e['pitch']); e['tick'] = max(0, e['tick'] + (st_.pop(0) if st_ else 0))
        evs.sort(key=lambda e: (e['tick'], e['type'] != 'off'))

def _gaps(steps, size=16, cap=4):
    steps = sorted(steps)
    out = {}
    for i, s in enumerate(steps):
        gap = (steps[(i + 1) % len(steps)] - s) % size or size
        out[s] = min(gap, cap)
    return out

def _pc_pitch(pc, lo):
    return lo + ((pc - lo) % 12)

def _deg_pitch(root, scale, dg, lo):
    """Altezza del grado dg (0 = tonica, n = ottava sopra) in ordine crescente: la tonica cade nella finestra [lo-6, lo+6) e i gradi salgono sempre,
    cosi' il contorno melodico scritto in gradi resta lo stesso in altezze (prima il pitch class era riportato nell'ottava sopra lo, e il grado dopo il 'giro' scendeva di quasi un'ottava)."""
    n = len(scale)
    return lo + ((root - lo + 6) % 12) - 6 + 12 * (dg // n) + scale[dg % n]

def _bass_pitch(pc, lo=28, hi=45):
    p = _pc_pitch(pc, lo)
    return p if p <= hi else p - 12

def _fold(p, lo=60, hi=83):
    while p < lo: p += 12
    while p > hi: p -= 12
    return p

# ================= BATTERIA (condivisa) =================

# ================= VARIAZIONE COL SEED =================
# Ogni genere ha un'identita' (ancore: kick sul battere, backbeat, dembow...) e il seed sposta/aggiunge/toglie il resto,
# cosi' due brani dello stesso genere hanno batteria, basso e armonia diversi.
BPM_RANGES = {
    'acid': [(120, 130)],      # guida Acid: tempo tipico 120-128 BPM, mediana 126
    'afro_house': [(120, 125)],
    'amapiano': [(110, 115)],
    'ambient': [(60, 90)],
    'armonico': [(60, 120)],
    'breakcore': [(170, 230)],
    'chiptune': [(112, 128)],
    'commerciale_90s': [(105, 128), (125, 138), (130, 142)],      # 59 brani: mediana 130-133 BPM, un quinto sopra i 138      # secondo range: Eurodance (mediana ~131 bpm nel Lakh clean)
    'deep': [(118, 126)],
    'disco': [(108, 132)],
    'drone': [(60, 100)],
    'drum_n_bass': [(160, 180)],
    'dub_techno': [(112, 130)],
    'dubstep': [(138, 142)],
    'edm_2000s': [(126, 130), (128, 134)],      # house 2000s: 127-136 BPM
    'elettronico': [(95, 140)],
    'funk': [(95, 120)],
    'future_bass': [(140, 160)],
    'glitch': [(80, 115), (128, 148)],
    'hardstyle': [(145, 155)],
    'harsh_noise': [(60, 120)],
    'hip_hop': [(85, 100), (85, 100), (96, 114)],      # MIDI con rullante su 2 e 4: 88-114 BPM, mediana circa 100
    'house_90s': [(118, 125), (122, 128), (126, 132), (128, 134)],      # 21 brani house: 123-140 BPM, mediana 128 (sono per lo piu' 2000s: la fascia bassa resta quella dei 90s)      # un seed su quattro e' 'progressive': piu' veloce (nei pack progressive i tempi sono 128-140)
    'hyperpop': [(120, 170)],
    'idm': [(100, 140)],
    'industrial': [(110, 140)],
    'jungle': [(160, 170)],
    'lowercase': [(104, 162)],
    'microsound': [(80, 100)],
    'minimal': [(110, 130)],
    'minimal_techno': [(125, 132)],
    'minimalismo_ritmico': [(100, 130)],
    'musique_concrete': [(60, 90)],
    'noise': [(60, 154)],
    'onkyo': [(50, 90)],
    'psytrance': [(140, 150)],
    'r&b': [(60, 110)],
    'reggae': [(66, 90), (66, 90), (88, 100)],      # fonti: roots 65-90 (spesso 70-80), lovers rock 70-90; sopra i 90 i MIDI di Marley/UB40
    'reggaeton': [(90, 100)],
    'jazz': [(100, 140), (100, 140), (140, 190), (70, 100)],      # 20 brani jazz: 71-222 BPM; ballad 70-100, medium swing 100-140, up-tempo 140-190
    'soul': [(60, 110), (95, 125)],      # soul piu' mosso (mediana ~116 bpm nel Lakh clean)
    'soulful_house': [(120, 125)],
    'space_disco': [(110, 130)],
    'sperimentale': [(88, 132)],
    'synthpop': [(111, 127), (122, 135)],      # tempi dei brani (elenco): 115-135, mediana 128
    'synthwave': [(80, 110)],
    'techno': [(123, 135), (130, 140), (136, 146)],      # 23 brani: 123-155 BPM, mediana 135
    'trance': [(120, 150)],
    'trap': [(130, 150)],
    'trip_hop': [(70, 90)],
    'uk_garage': [(128, 135)],
    'underground': [(72, 150)],
    'vaporwave': [(60, 80)],
}
LOOSE_SNARE = {'breakcore', 'glitch', 'hyperpop', 'idm', 'minimalismo_ritmico', 'sperimentale'}   # snare non vincolato al backbeat
JAZZ_SWING_P = 0.4        # probabilita' (per seed) del jazz 'swing' (ride in terzine, walking bass, kick leggero); altrimenti 'smooth/fusion' (ottavi dritti, rullante su 2 e 4): nei 45 brani jazz 11 su 38 con batteria sono in swing e 24 dritti
JAZZ_FUSION = {'kick': ['x--- ---- --x- ----', 'x--- --x- x--- --x-', 'x--- --x- x--- ----', 'x--x ---x --x- ----', 'x--- x--- x--- x---'],
               'hat': ['x-x- x-x- x-x- x-x-'] * 4 + ['x-X- x-X- x-X- x-X-'],
               'bass': ['x-x- x-x- x-x- x-x-', 'x--x --xx --x- --x-', 'x--- -xx- x--- ----', 'x--- ---- x--- x---', 'x-x- x-x- x--x --xx', 'x--- ---x x--- x-x-']}
HIPHOP_HALFTIME = 0.15     # probabilita' (per seed) del rullante solo sul 3 (half-time, come trap e alcuni brani hip hop dei MIDI analizzati)
REGGAE_BACKBEAT = 0.20     # probabilita' (per seed) di kick+rullante su 2 e 4 (stile ska/rocksteady, 6 brani su 10 nei MIDI analizzati); sul 3 il one-drop e' il default
REGGAE_ROCKERS = 0.15      # rockers: kick su 1 e 3, rimshot sul 3
REGGAE_STEPPERS = 0.15     # steppers: kick su tutti e quattro i quarti, rimshot sul 3
REGGAE_SKANK24 = 0.25      # probabilita' (per seed) che lo skank cada sui battiti 2 e 4 invece che sul levare di ogni tempo (2 brani su 9 nei MIDI analizzati, e come dicono le guide)
FIXED_KICK = {'commerciale_90s', 'synthpop', 'jazz', 'hip_hop', 'soul', 'disco', 'dubstep', 'future_bass', 'jungle', 'reggae', 'reggaeton', 'uk_garage'}   # il kick e' identita' del genere
BASS_FIXED = {'jazz', 'hip_hop', 'amapiano', 'hardstyle', 'jungle', 'psytrance', 'uk_garage'}   # il pattern di basso e' l'identita' del genere
GHOST_FIXED = {'jungle', 'trip_hop', 'soul', 'hip_hop', 'funk', 'r&b'}   # i ghost snare sono identita' del genere (Amen: 8, 10, 16)

def _default_bpm(name, g, seed):
    """BPM di default: se il genere ha un piano di tempo (Hyperpop) il valore centrale, altrimenti un BPM nel range del genere scelto dal seed."""
    plan = g.get('tempo_plan')
    return sorted(plan)[len(plan) // 2] if plan else seeded_bpm(name, g, seed)

def seeded_bpm(name, g, seed):
    rs = random.Random(int(seed) * 17 + 3)
    lo, hi = rs.choice(BPM_RANGES.get(name, [(g['bpm_default'], g['bpm_default'])]))
    return rs.randint(lo, hi)

def _mutate(pat, rs, anchors, cand, p_move, p_del, p_add, max_add):
    out = list(pat)
    for s in range(16):
        if out[s] and s not in anchors:
            r = rs.random()
            if r < p_del: out[s] = 0
            elif r < p_del + p_move:
                t = (s + rs.choice([-2, -1, 1, 2])) % 16
                if not out[t]: out[s], out[t] = 0, out[s]
    adds = 0
    for s in rs.sample(cand, len(cand)):
        if adds >= max_add: break
        if not out[s] and s not in anchors and rs.random() < p_add: out[s] = 1; adds += 1
    return out

def _vary_hat(hat, rs, groove, amount):
    out = list(hat)
    for s in range(16):
        if out[s]:
            r = rs.random()
            if s % 4 and r < amount * 0.6: out[s] = 0
            elif r < amount: out[s] = rs.choice([1, 2, 3])
        elif groove and rs.random() < amount * 0.35: out[s] = 3
    return out

# ================= LIBRERIA DI PATTERN PER GENERE =================
# Pattern reali a 16 step (x = colpo, X = accento, g = ghost, - = vuoto). Il seed sceglie una variante per kick / hat / basso
# (poi le mutazioni di vary_genre la rifiniscono). Dove il kick e' l'identita' del genere (four-on-the-floor, reggaeton) non c'e' la variante.
def _pat(s, binary=False):
    m = {'x': 1, 'X': 2, 'g': 3, '-': 0, '.': 0}
    out = [m[c] for c in s if c in m]
    assert len(out) == 16, s
    return [1 if v else 0 for v in out] if binary else out

PATTERN_LIB = {
 'acid': {'clap': ['---- x--- ---- x---', '---- x--- ---- x--x'],
      'hat': ['xxXx xxXx xxXx xxXx', '-x-X -x-X -x-X -x-X', 'x-X- x-X- x-X- x-X-', 'xgXg xgXg xgXg xgXg'],
      'bass': ['x-xx -x-x x-x- xx-x', 'x-x- xx-x x-xx -x-x', 'xx-x -xx- x-x- xx-x', 'x--x -x-x x-xx -x--']},
 'afro_house': {'hat': ['xgxg xgxg xgxg xgxg', 'xgxx xgxg xgxx xgxg', '-gxg -gxg -gxg -gxg'],
      'bass': ['--x- --x- --x- --x-', '--x- --x- --x- -xx-', 'x-x- --x- x-x- --x-', '-xx- -xx- -xx- -xx-'],
      'clap': ['---- x--- ---- x---', '---- x--- ---- x--x']},
 'amapiano': {'kick': ['x--- x--- x--- x---', 'x--- x--- x--- x---', 'x--- x--- x--- x---', 'x--- ---- x--- ----'],
      'hat': ['xgxg xgxg xgxg xgxg', 'x-xg x-xg x-xg x-xg', 'xgx- xgxg xgx- xgxg'],
      'bass': ['--x- -xx- --x- -x--', '--x- -x-- --x- x-x-', '--x- -xx- --x- -x-x', '--x- -xx- ---x -x--'],
      'clap': ['---- x--- ---- x---', '---- x--- ---- x--x']},
 'armonico': {'snare': ['---- x--- ---- x---', '---- x--- ---- x--x'],
      'hat': ['x-X- x-X- x-X- x-X-', 'xxXx xxXx xxXx xxXx'],
      'bass': ['x--- ---- x--- ----', 'x--- --x- x--- --x-', 'x-x- x-x- x-x- x-x-']},
 'breakcore': {'kick': ['x--- --x- -x-- x-x-', 'x-x- --x- ---x x--x', 'x--x --x- x--- -x-x', 'x-x- x--- -x-x --x-'],
      'hat': ['xxxx xxxx xxxx xxxx', 'xgxx xgxx xgxx xgxx', 'x-xx -xx- xx-x x-xx'],
      'bass': ['x--- x--- -x-- x-x-', 'x-x- --x- x--x -x--']},
 'chiptune': {'hat': ['--x- --x- --x- --x-', 'x-x- x-x- x-x- x-x-'],
      'bass': ['x--- ---- x--- ----', 'x-x- x-x- x-x- x-x-', 'x--- x--- x--- x---']},
 'commerciale_90s': {'clap': ['---- x--- ---- x---', '---- x--- ---- x--x'],
      'kick': ['x--- x--- x--- x---'] * 7 + ['x--- ---- x--- ----'],      # 59 brani eurodance/dance-pop: kick a quattro quarti nell'86%, su 1 e 3 nel 12%
      'hat': ['x-x- x-x- x-x- x-x-'] * 2 + ['x-X- x-X- x-X- x-X-', 'xxXx xxXx xxXx xxXx', 'xxx- xxx- xxx- xxx-', '--X- --X- --X- --X-'],      # ottavi nella meta' dei brani, sedicesimi in un terzo, levare in pochi
      'bass': ['x-x- x-x- x-x- x-x-', 'x--x --x- x--x --x-', 'x-xx -x-x x-xx -x-x', 'x-xx x-xx x-xx x-xx', '--x- --x- --x- --x-', 'x--- --x- x--- --x-']},      # pattern di basso piu' frequenti nei brani
 'deep': {'clap': ['---- x--- ---- x---', '---- x--- ---- x--x', '---- x--x ---- x---'],
      'hat': ['x-X- x-X- x-X- x-X-', 'xgXg xgXg xgXg xgXg', 'x-Xg x-Xg x-Xg x-Xg'],
      'bass': ['x--- --x- ---- --x-', 'x--x --x- --x- -x--', 'x-x- ---x --x- x---', 'x--- -x-- --x- x--x']},
 'disco': {'snare': ['---- x--- ---- x---', '---- x--- ---- x--x', '---- x--- ---x x---'],
      'kick': ['x--- x--- x--- x---'] * 16 + ['x--- ---- x--- ----'] * 2 + ['x--- ---x x--- ----', 'x--- ---- x--- x---'],       # su 20 brani: 16 four-on-the-floor, 2 con kick solo su 1 e 3 (Boogie Wonderland, Funky Town), Boogima e Get Down sincopati
      'hat': ['x-x- x-x- x-x- x-x-'] * 3 + ['x-X- x-X- x-X- x-X-'] * 2 + ['xgXg xgXg xgXg xgXg'],      # 8vi in 16 brani su 20, 16esimi negli altri
      'bass': ['x-x- x-x- x-x- x-x-'] * 2 + ['x-x- x-x- ---- x---', 'x-x- ---- x-x- --x-', 'x--- --x- x--- --x-', 'x--- --x- ---- --x-', 'x--- x--- x--- x---']},   # pattern di basso dei MIDI disco (i 5 pattern in piu' dei secondi 10 brani portavano i colpi dispari al 22% contro il 14% dei file, quindi non sono inclusi)
 'drum_n_bass': {'snare': ['---- x--- ---- x---', '---- x--- ---- x--x', '---- x--x ---- x---'],
      'kick': ['x--- ---- --x- ----', 'x--- --x- --x- ----', 'x--- ---- --x- --x-', 'x--x ---- --x- ----'],
      'hat': ['xxxx xxxx xxxx xxxx', 'xgxg xgxg xgxg xgxg', 'x-xx x-xx x-xx x-xx'],
      'bass': ['x--- ---x --x- ----', 'x--x ---- x--- --x-', 'x--- --x- ---x ----', 'x-x- ---- --x- x---']},
 'dub_techno': {'clap': ['---- x--- ---- x---', '---- ---- ---- x---', '---- x--- ---- ----'],
      'hat': ['--X- --X- --X- --X-', 'x-X- x-X- x-X- x-X-', '--X- ---- --X- ----'],
      'bass': ['x--- ---- x--- ----', 'x--- ---x ---- x---', 'x--- ---- x--x ----', 'x--- --x- ---- ----']},
 'dubstep': {'kick': ['x--- ---- ---- ----', 'x--- --x- --x- ----', 'x--- ---- --x- ----', 'x--- --x- ---- ----', 'x--- ---- x--- ----'],
      'hat': ['xgxg xgxg xgxg xgxg', 'x-x- x-x- x-x- x-x-', 'x-xg x-xg x-xg x-xg'],
      'bass': ['x--- ---- x--- ----', 'x--- --x- x--- ----', 'x--- ---- x--x ----', 'x--x ---- x--- ----']},
 'edm_2000s': {'clap': ['---- x--- ---- x---', '---- x--- ---- x--x'],
      'hat': ['xxXx xxXx xxXx xxXx', '--X- --X- --X- --X-', 'x-X- x-X- x-X- x-X-'],
      'bass': ['--x- --x- --x- --x-', 'x-x- x-x- x-x- x-x-', '-xx- -xx- -xx- -xx-', 'xxxx xxxx xxxx xxxx', 'x--x --x- x--x --x-', 'x-x- x--x --x- x-x-', 'x--- x-x- x-x- ----', 'x-x- x-xx x-x- x-x-']},
 'elettronico': {'clap': ['---- x--- ---- x---', '---- x--- ---- x--x'],
      'hat': ['x-X- x-X- x-X- x-X-', 'xxXx xxXx xxXx xxXx', '--X- --X- --X- --X-'],
      'bass': ['x--x --x- x--x --x-', 'x-x- x-x- x-x- x-x-', 'x--- x--- x--x -x--']},
 'funk': {'snare': ['---- x--- ---- x---', '---- x--x ---- x---', '---- x--- ---x x---', '---- x--- ---- x-x-'],
      'kick': ['x--x ---- x-x- ----', 'x--- --x- x--x ----', 'x-x- --x- x--- -x--', 'x--x -x-- x-x- ----',
               'xx-- ---x --x- -x--', 'x-x- -x-- x--- ----', 'x--x ---- x-xx ----'],      # ultimi 3: kick funk del pack Instant Drum Patterns
      'hat': ['Xxxx Xxxx Xxxx Xxxx', 'xgxg xgxg xgxg xgxg', 'Xxgx Xxgx Xxgx Xxgx', 'x-x- x-x- x-x- x-x-', 'x-x- x-x- x-x- x-x-', 'xxxx -xxx xxxx -xxx'],      # ottavi e sedicesimi con pause, come nel pack
      'bass': ['x--x -x-x x--- x-x-', 'x-x- -x-x x--x --x-', 'x--x x--- x-x- -x--', 'x-xx --x- x--x -x--']},
 'future_bass': {'kick': ['x--- ---- x--- ----', 'x--- x--- x--- x---', 'x--- ---- x--- --x-', 'x--x ---- x--- ----'],
      'hat': ['xgxg xgxg xgxg xgxg', 'xxxx xxxx xxxx xxxx', 'x-xx x-xx x-xx x-xx'],
      'bass': ['x--- ---- x--- ----', 'x--- ---- x--x ----', 'x--- --x- x--- ----']},
 'glitch': {'snare': ['---- ---- x--- ----', 'x--- ---- x--- ----', '---- ---- x--- --x-'],
      'kick': ['x--- ---- x--- ----', 'x--- ---x x--- ----', 'x--- ---- x-x- ----'],
      'hat': ['xxxx xxxx xxxx xxxx', 'x-xx -xx- x-xx -xxx', 'xgxx xgxg xxgx xgxx'],
      'bass': ['x--- x--- x-x- ----', 'x-x- ---- x--x ----']},
 'hardstyle': {'hat': ['--x- --x- --x- --x-', '--X- --X- --X- --X-'],
      'bass': ['--x- --x- --x- --x-'],
      'clap': ['---- x--- ---- x---', '---- x--- ---- x--x']},
 'hip_hop': {'snare': ['---- x--- ---- x---'] * 5 + ['---- x--- ---- x--x'],      # nei MIDI il rullante e' quasi sempre solo su 2 e 4 (83% dei colpi)
      'kick': ['x--- --x- x--- ----', 'x--- --x- x-x- ----', 'x-x- ---- x--- --x-', 'x--- ---x x--- -x--',
               'x--x ---- --x- ----', 'x--x ---- x--x ----', 'x-x- --x- x-x- --x-', 'x-x- ---x x-x- ----', 'x-x- -x-- x-x- ----'],      # ultimi 5: kick dei MIDI hip hop
      'hat': ['x-x- x-x- x-x- x-x-'] * 4 + ['x-x- xgxg x-x- xgxg', 'xgxg xgxg xgxg xgxg'],      # ottavi in 6 brani su 10 con hi-hat, sedicesimi negli altri
      'bass': ['x--- ---- ---- ----'] * 2 + ['x--- ---- ---- x---', 'x--- ---- x--- ----', 'x--- ---- x--- --x-', 'x-x- x-x- x-x- x-x-']},      # basso rado: mediana 2 note per battuta nei MIDI
 'house_90s': {'hat': ['--X- --X- --X- --X-', 'x-X- x-X- x-X- x-X-'],
      'bass': ['--x- --x- --x- --x-', '--x- --x- --xx --x-', 'x-x- --x- --x- x---',
               'x--x --x- x--x --x-', 'x-x- x-x- x-x- x-x-', 'x--- x--- x--- x---', 'x-x- x--x --x- x-x-', 'x--- x-x- x-x- ----'],      # ultimi 5: basso dei MIDI house (20 brani, mediana 6 note per battuta)
      'clap': ['---- x--- ---- x---', '---- x--- ---- x--x', '---- x--x ---- x---']},
 'hyperpop': {'kick': ['x--- ---- x--- ----', 'x-x- --x- x--x ----', 'x--x --x- --x- x-x-', 'x-x- x--- --x- -x-x', 'x--- -x-x x--x ----'],
      'hat': ['xxxx x-xx xxx- xxxx', 'x-xx -xxx x-x- xxxx', 'xgxx xgxg xxxg xxgx'],
      'bass': ['x--- ---- x--- ----', 'x--x -x-- x-x- --x-', 'x--- ---x x--- -x--']},
 'idm': {'kick': ['x--x -x-x ---x --x-', 'x-x- -x-- x--x -x--', 'x--x --x- -x-x x---', 'x-x- --x- x--x --x-'],
      'hat': ['x-xg xgx- gxxg x-xg', 'xxgx -xgx xgxx gx-x', 'x-x- xxg- x-xg -xxx'],
      'bass': ['x--x -x-- x-x- -x--', 'x-x- --x- x--x x---']},
 'industrial': {'snare': ['---- x--- ---- x---', '---- x--- ---- x--x'],
      'hat': ['xxxx xxxx xxxx xxxx', 'x-X- x-X- x-X- x-X-', 'xxXx xxXx xxXx xxXx'],
      'bass': ['xxxx xxxx xxxx xxxx', 'x-x- x-x- x-x- x-x-', 'x--x x--x x-x- x-x-']},
 'jungle': {'kick': ['x--- --x- --x- ----', 'x--x --x- --x- ----', 'x--- --x- --x- --x-'],
      'hat': ['xgxg xgxg xgxg xgxg', 'x-xg x-xg x-xg x-xg', 'xxxx xxxx xxxx xxxx'],
      'bass': ['-xxx -xxx -xxx -xxx', '-xxx -xxx -xxx -xx-', '-xxx -xxx -xx- -xxx']},
 'minimal': {'hat': ['xxxx xxxx xxxx xxxx', 'x-x- x-x- x-x- x-x-', 'x-xg x-xg x-xg x-xg'],
      'bass': ['x--- ---- x--- ----', 'x--x ---- x--- -x--', 'x-x- ---- x--- ----']},
 'minimal_techno': {'hat': ['xxxx xxxx xxxx xxxx', 'x-xx x-xx x-xx x-xx', 'xgxx xgxx xgxx xgxx', 'x-X- x-X- x-X- x-X-'],
      'bass': ['x--x --x- --x- x---', 'x--- x--- --x- ----', 'x-x- ---x --x- ----', 'x--- --x- x--- ---x']},
 'minimalismo_ritmico': {'kick': ['x--x --x- --x- x---', 'x--- x--x --x- --x-', 'x-x- --x- x--- x-x-'],
      'hat': ['xxxx xxxx xxxx xxxx', 'x-x- xx-x x-x- xx-x'],
      'bass': ['x--x --x- --x- x---', 'x-x- x--x --x- ----']},
 'psytrance': {'hat': ['--x- --x- --x- --x-', '--X- --X- --X- --X-', 'x-x- x-x- x-x- x-x-'],
      'bass': ['-xxx -xxx -xxx -xxx', '-xxx -xxx -xxx -xx-', '-xxx -xxx -xxx -x-x']},
 'r&b': {'snare': ['---- x--- ---- x---', '---- x--- ---- x--x', '---- x--- --x- x---'],
      'kick': ['x--- --x- x--- ----', 'x--- --x- x--- -x--', 'x--- ---x x--- --x-', 'x-x- ---- x--- --x-',
               'x-x- --x- --x- ----', 'x--x ---x -x-x -x--', 'x-xx ---- x--x ----'],      # ultimi 3: kick R&B del pack
      'hat': ['x-x- x-x- x-x- x-x-'] * 4 + ['xgxg xgxg xgxg xgxg', '--x- --x- --x- --x-'],      # ottavi nei MIDI soul e nel pack (67% delle battute R&B)
      'bass': ['x--- --x- x--- --x-', 'x--- ---x --x- x---', 'x-x- --x- x--- ----']},
 'reggae': {'hat': ['g-X- g-X- g-X- g-X-'] * 2 + ['x-X- x-X- x-X- x-X-'] * 2 + ['g-x- x-x- x-x- x-x-', 'g-X- x-X- g-X- x-Xg'],      # accento sulle 'e' (il levare): nei MIDI l'hi-hat e' piu' forte sul levare in 6 brani su 10
      'bass': ['x--- ---- x--- ----', 'x--x ---- x--x ----', '---- --x- x--x --x-', 'x--- --x- x--- -x--',
              'x-x- x--- ---- xxx-', 'x-x- x--- --x- x---', 'x--x -xx- --x- xx--', 'x--x ---x x--x x--x']},      # ultimi 4: pattern di basso ricavati da MIDI di Marley/UB40
 'reggaeton': {'hat': ['x-x- x-x- x-x- x-x-', '--x- --x- --x- --x-', 'x-xx x-xx x-xx x-xx', 'x-x- x-xx x-x- x-xx', 'x--x x-x- x--x x-x-'],      # ultimo: hi-hat che segue il dembow (Gasolina)
      'bass': ['x--x --x- x--- ----', 'x--x --x- x--x --x-', 'x--- --x- x--x ----']},
 'jazz': {'kick': ['x--- x--- x--- x---'] * 3 + ['x--- ---- ---- ----', 'x--- ---- --x- ----'],      # kick leggero sui quarti (feathering) o rado
      'hat': ['x--- x-X- x--- x-X-'] * 3 + ['x--- x-X- x-x- x-X-'],                                  # ride 'spang-a-lang': quarti + il levare del 2 e del 4 (in swing)
      'bass': ['x--- x--- x--- x---'] * 5 + ['x--- x--- x--- x-x-']},                                # walking bass sui quarti (60-93% dei colpi nei brani acustici)
 'soul': {'snare': ['---- x--- ---- x---', '---- x--- ---- x--x'],
      'kick': ['x--- ---- x--- ----', 'x--- ---x x--- ----', 'x--- --x- x--- --x-', 'x--- ---x x--- ---x', 'x--- ---- x-x- --x-', 'x--- ---x x-x- ----'],      # kick dei MIDI soul (1 e 3 con spinte sincopate)
      'hat': ['x-x- x-x- x-x- x-x-'] * 3 + ['x-xg x-xg x-xg x-xg', 'x-x- x-xg x-x- x-xg'],      # ottavi nella maggior parte dei brani, con qualche sedicesimo
      'bass': ['x--- ---- x--- --x-', 'x--- --x- ---- x-x-', 'x--- ---x x--- -x-x', 'x--- ---x x--x x--x', 'x--- x-x- x-x- x-x-', 'x-xx -xx- x-x- x-x-']},    # pattern di basso dei MIDI soul (3-9 note per battuta)
 'soulful_house': {'hat': ['xgXg xgXg xgXg xgXg', 'x-Xg x-Xg x-Xg x-Xg'],
      'bass': ['--x- --x- --x- --x-', '--x- --x- -xx- --x-', 'x-x- --x- --x- x---'],
      'clap': ['---- x--- ---- x---', '---- x--- ---- x--x']},
 'space_disco': {'hat': ['xxXx xxXx xxXx xxXx', 'x-X- x-X- x-X- x-X-'],
      'bass': ['x-x- x-x- x-x- x-x-', 'x-x- x-x- x-xx x-x-', 'x-xx x-x- x-xx x-x-'],
      'snare': ['---- x--- ---- x---', '---- x--- ---- x--x']},
 'sperimentale': {'kick': ['x--- ---x --x- ----', 'x-x- --x- ---- x---', 'x--x ---- -x-- x---'],
      'hat': ['x-x- -xx- x--x -x--', 'xxxx ---- xxxx ----', 'x-xx -x-x x-x- xx--'],
      'bass': ['x--- x--x ---x ----', 'x-x- ---- x--x -x--']},
 'synthpop': {'clap': ['---- x--- ---- x---', '---- x--- ---- x--x'],
      'kick': ['x--- x--- x--- x---'] * 7 + ['x--- ---- x--- ----'] * 4,      # 11 brani synth pop: 7 con kick a quattro quarti, 4 solo su 1 e 3
      'hat': ['x-X- x-X- x-X- x-X-', 'xxXx xxXx xxXx xxXx', 'x-x- x-x- x-x- x-x-'],
      'bass': ['x-x- x-x- x-x- x-x-', 'xxxx xxxx xxxx xxxx', 'x--x x--x x--x x--x']},
 'synthwave': {'hat': ['x-x- x-x- x-x- x-x-', 'xxxx xxxx xxxx xxxx', 'x-X- x-X- x-X- x-X-'],
      'bass': ['xxxx xxxx xxxx xxxx', 'x-x- x-x- x-x- x-x-', 'x-xx x-xx x-xx x-xx'],
      'snare': ['---- x--- ---- x---', '---- x--- ---- x--x']},
 'techno': {'clap': ['---- x--- ---- x---', '---- x--- ---- x--x', '---- ---- ---- ----', '---- ---- ---- ----', '---- ---- ---- ----'],      # 3 varianti su 5 senza clap: 11 brani techno su 16 non hanno clap ne' rullante
      'hat': ['x-x- x-x- x-x- x-x-'] * 2 + ['x-X- x-X- x-X- x-X-'] * 2 + ['--X- --X- --X- --X-'] * 2 + ['xxXx xxXx xxXx xxXx', 'xxx- xxx- xxx- xxx-'],      # techno puro: ottavi in 8 brani su 16, levare 3, sedicesimi 4
      'bass': ['-xxx -xxx -xxx -xxx', '-x-x -x-x -x-x -x-x', '--x- --x- --x- --x-', 'x-x- x-x- xxx- x-x-', 'xxx- xxxx xxx- x-x-', 'x-xx xxxx x-xx x-xx',
               'x-xx -x-x x-xx -x-x', 'x--x x-x- xx-x x---', 'x-x- x-x- x-x- x-x-', 'x--- x--- x--- x---', 'x--- ---- ---- ----']},
 'trance': {'snare': ['---- x--- ---- x---', '---- x--- ---- x--x'],
      'hat': ['xxXx xxXx xxXx xxXx', '--X- --X- --X- --X-', 'x-X- x-X- x-X- x-X-'],
      'bass': ['--x- --x- --x- --x-', '-xx- -xx- -xx- -xx-', '--x- --xx --x- --xx', '-x-x -x-x -x-x -x-x']},
 'trap': {'kick': ['x--- --x- ---- ----', 'x--- --x- --x- ----', 'x--x ---- --x- ----', 'x--- ---- -x-- x---'],
      'hat': ['xxxx xxxx xxxx xxxx', 'x-xx x-xx xxxx x-xx', 'xxgx xxgx xxxg xxgx'],
      'bass': ['x--- ---- ---- ----', 'x--- --x- ---- ----', 'x--- ---- --x- ----', 'x--x ---- --x- ----']},
 'trip_hop': {'kick': ['x--- --x- ---- ----', 'x--- ---- x--- ----', 'x--- --x- x--- ----', 'x--- --x- ---- x---'],
      'hat': ['x-g- x-g- x-g- x-g-', 'xgxg xgxg xgxg xgxg', 'x--g x--g x--g x-xg'],
      'bass': ['x--- ---- x--- ----', 'x--- --x- x--- ----', 'x--- ---- x--- --x-'],
      'snare': ['---- x--- ---- x---', '---- x--- ---- x--x']},
 'uk_garage': {'kick': ['x--- ---- x--- ----', 'x--- --x- x--- ----', 'x--- ---- x--- --x-', 'x--- --x- x--- --x-'],
      'hat': ['xgxg xgxg xgxg xgxg', 'x-xg x-xg x-xg x-xg', 'xgxx xgxg xgxx xgxg'],
      'bass': ['--x- --x- --x- --x-', '--x- --x- ---x --x-', '--x- x-x- --x- ----', 'x-x- --x- --x- x---'],
      'snare': ['---- x--- ---- x---', '---- x--- ---- x--x', '---- x--- --x- x---']},
 'underground': {'kick': ['x--- ---- x--- ----', 'x--- ---x x--- ----', 'x--- --x- x--- ----'],
      'hat': ['x--x --x- x--x --x-', 'x--x --x- x--x --xx', 'x--x -xx- x--x -xx-'],
      'bass': ['x--x --x- x--x --x-', 'x--x --x- x--x -x--', 'x--x -xx- x--x -xx-']},
 'vaporwave': {'kick': ['x--- ---- x--- ----', 'x--- ---- x--- -x--'],
      'hat': ['g-g- g-g- g-g- g-g-', 'x-g- x-g- x-g- x-g-'],
      'bass': ['x--- ---- x--- ----', 'x--- ---- x--x ----']},
}
for _g, _d in PATTERN_LIB.items():            # controllo all'avvio: ogni pattern deve avere 16 step
    assert _g in GENRES, _g
    for _k, _vs in _d.items():
        for _s in _vs: _pat(_s)

def vary_genre(g, seed, name=None):
    """Copia del genere con pattern variati in modo deterministico dal seed (+ 'alt': variante B per le frasi pari)."""
    if g.get('profile_fixed'): return dict(g)                 # brano simile: i pattern del profilo non si variano
    g2 = dict(g)
    rs = random.Random(int(seed) * 7919 + 11)
    kick, bass = list(g['kick']), list(g['bass'])
    lib = PATTERN_LIB.get(name or g.get('_name'), {})
    if lib.get('kick'): kick = _pat(rs.choice(lib['kick']), True)
    if lib.get('bass'): bass = _pat(rs.choice(lib['bass']), True)
    hat_src = _pat(rs.choice(lib['hat'])) if lib.get('hat') else list(g['hat'])
    four = all(kick[i] for i in (0, 4, 8, 12))
    groove = not four
    if any(kick):
        if not four and name not in FIXED_KICK:
            kick = _mutate(kick, rs, {0}, [3, 6, 7, 10, 11, 14, 15], 0.35, 0.12, 0.4, 2)
    snare, clap = list(g.get('snare', [0] * 16)), list(g.get('clap', [0] * 16))
    if lib.get('snare'): snare = _pat(rs.choice(lib['snare']), True)
    if lib.get('clap'): clap = _pat(rs.choice(lib['clap']), True)
    if (name or g.get('_name')) == 'hip_hop' and rs.random() < HIPHOP_HALFTIME: snare = _pat('---- ---- x--- ----', True)
    _jfusion = False
    if (name or g.get('_name')) == 'jazz' and rs.random() >= JAZZ_SWING_P:
        _jfusion = True
        kick = _pat(rs.choice(JAZZ_FUSION['kick']), True); snare = _pat('---- x--- ---- x---', True)
        hat = _pat(rs.choice(JAZZ_FUSION['hat'])); bass = _pat(rs.choice(JAZZ_FUSION['bass']), True)
    if (name or g.get('_name')) == 'reggae':
        _r = rs.random()
        if _r < REGGAE_BACKBEAT: kick = _pat('---- x--- ---- x---', True); snare = list(kick)
        elif _r < REGGAE_BACKBEAT + REGGAE_ROCKERS: kick = _pat('x--- ---- x--- ----', True)
        elif _r < REGGAE_BACKBEAT + REGGAE_ROCKERS + REGGAE_STEPPERS: kick = _pat('x--- x--- x--- x---', True)
    if any(snare) and name in LOOSE_SNARE:
        snare = _mutate(snare, rs, {s for s in range(0, 16, 4) if snare[s]}, [2, 3, 6, 7, 10, 11, 14, 15], 0.3, 0.1, 0.3, 2)
    ghost = list(g.get('ghost', [0] * 16))
    if any(ghost) and name not in GHOST_FIXED:
        cand = [s for s in range(16) if s % 4 and not snare[s]]
        ghost = [0] * 16
        for s in rs.sample(cand, rs.randint(2, min(5, len(cand)))): ghost[s] = 1
    if any(bass) and name not in BASS_FIXED:
        bass = _mutate(bass, rs, {0}, [2, 3, 6, 7, 10, 11, 14, 15], 0.15 if four else 0.3, 0.1 if four else 0.15, 0.2 if four else 0.35, 1 if four else 2)
    hat = _vary_hat(hat_src, rs, groove, 0.10 if four else 0.2) if any(g['hat']) else list(g['hat'])
    g2.update(kick=kick, snare=snare, clap=clap, ghost=ghost, bass=bass, hat=hat)
    if (name or g.get('_name')) == 'techno': g2['open_voicing'] = rs.random() < 0.5      # 5 brani techno su 9 con accordi hanno voicing aperto (estensione 18-47 semitoni)
    if (name or g.get('_name')) == 'jazz':
        g2['swing8'] = 0 if _jfusion else rs.choice([0.16, 0.16, 0.16, 0.16, 0.11])      # swing: levare in terzine (0,63-0,75 nei brani acustici); fusion/smooth: ottavi dritti
        if _jfusion: g2.update(hat_note=GM_HAT_CLOSED, kick_scale=1.0, pedal_hat=False, ghost=[0] * 16, clap=[0] * 16)
    if (name or g.get('_name')) == 'hip_hop': g2['chord_off'] = rs.choice([0, 0, 0, 0, 2])      # accordi sul battere (80% nei MIDI)
    if (name or g.get('_name')) == 'soul': g2.update(swing8=rs.choice([0, 0, 0, 0, 0, 0.16, 0.16]), chord_off=rs.choice([0, 0, 0, 0, 0, 2]))      # accordi sul battere (67% nei MIDI), a volte sul levare      # 7 brani su 10 dritti, 3 con ottavi in terzine
    if (name or g.get('_name')) == 'reggae':
        if rs.random() < REGGAE_SKANK24: g2.update(chord_off=0, skank24=True)
        g2['swing8'] = rs.choice([0, 0, 0, 0.08, 0.125, 0.16, 0.16])      # ottavi del levare dritti o in swing (nei MIDI: 4 brani su 10 dritti, gli altri con levare ritardato)
        g2['skank_double'] = rs.random() < 0.4                              # secondo colpo (un sedicesimo dopo il levare): 'double skank' / bubble
    # linea di percussioni del seed (rimshot / claves / shaker / tamburello / cowbell) sui levare, solo nel drop
    taken = {s for s in range(16) if kick[s] or snare[s]}
    cand = [s for s in (2, 3, 6, 7, 10, 11, 14, 15) if s not in taken]
    def _perc():
        out = [0] * 16
        for s in rs.sample(cand, min(len(cand), rs.randint(2, 4))): out[s] = 1
        return out
    perc = _perc() if any(kick) or any(g['hat']) else [0] * 16
    g2['perc'], g2['perc_note'] = perc, rs.choice([GM_RIMSHOT, 75, 70, 54, 56])
    if g.get('swing'): g2['swing'] = round(g['swing'] * rs.uniform(0.7, 1.3), 3)
    g2['arp_density'] = min(0.95, g['arp_density'] * rs.uniform(0.8, 1.25))
    # variante B (usata nella seconda meta' di ogni frase di 8 battute del drop)
    alt = {'kick': kick, 'snare': snare, 'clap': clap, 'ghost': ghost, 'hat': hat, 'perc': _perc() if any(perc) else perc}
    if any(kick) and not four and name not in FIXED_KICK:
        alt['kick'] = _mutate(kick, rs, {0}, [3, 6, 7, 10, 11, 14, 15], 0.2, 0.08, 0.35, 1)
    if any(hat): alt['hat'] = _vary_hat(hat, rs, groove, 0.14)
    g2['alt'] = alt
    return g2

# ================= TRANSIZIONI (crash, reverse, pausa prima del drop, fill di fine sezione) =================
GM_CRASH, GM_REVERSE = 49, 119
TOMS = (50, 48, 47, 45)
# Generi con transizioni "forti" (pausa di un beat + reverse prima del drop); gli altri hanno transizioni morbide (crash leggero, fill piccoli)
BIG_TRANSITIONS = frozenset({'acid', 'breakcore', 'commerciale_90s', 'drum_n_bass', 'dubstep', 'edm_2000s', 'elettronico', 'future_bass', 'hardstyle', 'hyperpop', 'industrial', 'jungle', 'psytrance', 'synthpop', 'techno', 'trance', 'trap'})

def _entry_strong(layers, prev):
    """Una sezione 'forte': entra il backbeat (clap) o rientra il kick."""
    return ('clap' in layers and 'clap' not in prev) or ('kick' in layers and 'kick' not in prev and bool(prev))

def _pause_before(nxt_layers, cur):
    """Prima del drop: pausa se la sezione corrente ha la rullata o non ha il kick."""
    return _entry_strong(nxt_layers, cur) and bool((cur & {'roll', 'rolls'}) or 'kick' not in cur)

def _transition_fill(L, big):
    """Fill di fine sezione: [(step, nota, velocity)], scelto a caso (cambia a ogni transizione)."""
    S = GM_SNARE
    t = random.choice(['snare16', 'tom', 'snare8', 'open', 'kicksn'] if big else ['open', 'tom'])
    if t == 'snare16': f = [(L - 4, S, 70), (L - 3, GM_TOM_HIGH, 85), (L - 2, S, 100), (L - 1, GM_TOM_HIGH, 115)]
    elif t == 'tom': f = [(L - 4, TOMS[0], 80), (L - 3, TOMS[1], 88), (L - 2, TOMS[2], 96), (L - 1, TOMS[3], 108)]
    elif t == 'snare8': f = [(L - 8, S, 60), (L - 6, S, 72), (L - 4, S, 84), (L - 2, S, 100), (L - 1, S, 112)]
    elif t == 'open': f = [(L - 2, GM_CLAP, 95), (L - 1, GM_HAT_OPEN, 100)]
    else: f = [(L - 4, GM_KICK, 110), (L - 3, S, 90), (L - 2, GM_KICK, 110), (L - 1, S, 115)]
    return [x for x in f if x[0] >= 0]

def build_drum_events(g, secmap, bm=None):
    """Batteria a strati secondo la timeline del genere: kick, hat, clap (snare+clap sul backbeat), open hat, perc entrano ed escono
    per sezione; fill ogni 8 battute con 'fill'; rullata di snare con 'roll' (ultime 4 battute) o 'rolls' (ultime 2, piano).
    Transizioni (g['transitions'], default attive): crash sui cambi forti, fill diverso a ogni fine sezione e, nei generi 'big',
    reverse cymbal + un beat di pausa prima del drop."""
    if is_drumless(g): return []
    ev, q, R = [], TICKS_BEAT // 4, random.randint
    bm = bm or plan_meter(g, len(secmap), False)
    use_tr = g.get('transitions', True)
    big = g.get('_name') in BIG_TRANSITIONS
    pat_a = {'kick': g['kick'], 'snare': g.get('snare', [0] * 16), 'clap': g.get('clap', [0] * 16), 'ghost': g.get('ghost', [0] * 16), 'hat': g['hat'], 'perc': g.get('perc', [0] * 16)}
    pat_b = g.get('alt') or pat_a
    lazy = int(g.get('lazy', 0) * (TICKS_BEAT // 4))   # snare dietro la griglia (hip hop, R&B, soul)
    for bar, B in enumerate(secmap):
        layers, idx, length, prev = B['layers'], B['idx'], B['length'], B['prev']
        m = bm[bar]; base, L, pi, gst = m['start'], m['L'], m['idx'], set(m['gstarts'])
        nxt = secmap[bar + 1] if bar + 1 < len(secmap) else None
        new_sec = bool(nxt and nxt['idx'] == 0)
        # crash all'inizio di una sezione forte (o quando il kick esce / entrano molti strati insieme)
        crash_now = False
        if use_tr and idx == 0 and bar > 0 and not B.get('ladder'):
            strong_in = _entry_strong(layers, prev)
            kick_out = 'kick' in prev and 'kick' not in layers
            if strong_in or (big and (kick_out or len(layers - prev) >= 3)):
                crash_now = True
                _note(ev, base, TICKS_BEAT * 2, GM_CRASH, (105 if big else 72) - (15 if (kick_out and not strong_in) else 0) + R(0, 8), DRUM_CH)
        # reverse cymbal + pausa di un beat prima del drop
        pause_from = None
        if use_tr and big and new_sec and _pause_before(nxt['layers'], layers) and L >= 8 and not B.get('ladder'):
            pause_from = L - 4
            sb = bar - 1 if idx >= 1 else bar
            rn = g.get('reverse_note', GM_REVERSE)
            if rn is not None: _note(ev, bm[sb]['start'], base + L * q - bm[sb]['start'], rn, 85, DRUM_CH)
        if not (layers & DRUM_LAYERS): continue
        strong = {0, 8} if L == 16 else {0}
        open_steps = {e - 2 for e in m['ends']}
        P = pat_b if ('clap' in layers and idx % 8 >= 4) else pat_a
        roll_any = bool(layers & {'roll', 'rolls'})
        energy = 'clap' in layers or roll_any
        N = min(4 if 'roll' in layers else (2 if 'rolls' in layers else 0), length)
        in_roll = bool(N) and idx >= length - N
        rr = idx - (length - N) if in_roll else 0
        roll_skip = ([4, 2, 2, 1] if N == 4 else [2, 1])[-N:][rr] if in_roll else 0
        roll_amp = 70 if 'roll' in layers else 40
        sn_shift = 4 if g.get('snare_shift') and (idx // 2) % 2 == 1 else 0   # drill: snare dal beat 3 al beat 4 ogni 2 battute
        # fill di fine sezione (diverso a ogni transizione)
        tfill = []
        if use_tr and new_sec and idx == length - 1 and pause_from is None and not in_roll and L >= 8 and not B.get('ladder') and (layers & {'kick', 'clap'}) and nxt['layers'] != layers:
            tfill = _transition_fill(L, big)
        fill_set = {x[0] for x in tfill}
        fill_bar = 'fill' in layers and idx % 8 == 7 and not tfill
        trip_bar = bool(g.get('hat_triplet')) and 'clap' in layers and idx % 4 == 3 and L >= 8
        # Roll di hi-hat (trap): raffica di 1/32, terzine di 1/32 o 1/64 come accento. Mai sopra kick, rullante o ghost; velocity che cresce verso la battuta
        # successiva o decresce dopo l'attacco prima del rullante. Fonti: guide di produzione trap (roll "prima di uno snare o a fine frase"), non dati misurati.
        roll_plan, roll_cover = {}, set()
        if g.get('hat_roll') and 'clap' in layers and 'hat' in layers and L == 16 and not in_roll and not fill_bar and not tfill and not trip_bar and pause_from is None:
            def _free(st_): return not (P['kick'][pi[st_]] or P['snare'][(pi[st_] - sn_shift) % 16] or P['ghost'][pi[st_]])
            cands = []
            if idx % 2 == 1: cands += [(14, 2, 'cresc'), (15, 1, 'cresc')]
            if idx % 4 == 2: cands += [(s_ - 1, 1, 'decay') for s_ in range(1, L) if P['snare'][(pi[s_] - sn_shift) % 16]]
            cands = [c for c in cands if all(_free(c[0] + k) for k in range(c[1]))]
            if cands and random.random() < g['hat_roll']:
                st_, span_, d_ = random.choice(cands)
                roll_plan[st_] = (random.choice((2, 2, 3, 3, 4)), span_, d_); roll_cover = set(range(st_, st_ + span_))
        for s in range(L):
            if pause_from is not None and s >= pause_from: continue
            p = pi[s]
            tick = base + s * q
            sw = int(g['swing'] * q) if s % 2 == 1 else (int(g.get('swing8', 0) * 4 * q) if s % 4 == 2 else 0)
            # KICK
            if 'kick' in layers and P['kick'][p] and s not in fill_set:
                if not energy: vel = (110 + R(0, 5)) if s in gst else (95 + R(0, 10))
                else:          vel = (120 + R(0, 5)) if s in gst else (100 + R(0, 10))
                if s in strong: vel += 10
                vel = int(vel * g.get('kick_scale', 1.0))      # jazz: kick 'feathered' (leggerissimo)
                _note(ev, tick, q // 2, GM_KICK, vel, DRUM_CH)
            # HI-HAT (con 'open': open hat sui levare al posto del chiuso)
            hat_on = 'hat' in layers and P['hat'][p]
            op = 'open' in layers and s in open_steps
            if s in roll_cover:
                hat_on = op = False
                if s in roll_plan:
                    n_, span_, d_ = roll_plan[s]; tot = n_ * span_
                    for i_ in range(tot):
                        f_ = i_ / max(1, tot - 1)
                        v_ = (55 + int(45 * f_)) if d_ == 'cresc' else (100 - int(45 * f_))
                        _note(ev, tick + i_ * q // n_, max(1, q // n_ - 6), g.get('hat_note', GM_HAT_CLOSED), v_ + R(-4, 4), DRUM_CH)
            if trip_bar and s >= L - 4:                                  # roll di hi-hat in terzine (1/8T) nell'ultimo beat ogni 4 battute
                if s == L - 4:
                    for i_ in range(3): _note(ev, tick + i_ * (4 * q // 3), 4 * q // 3 - 10, GM_HAT_CLOSED, 68 + i_ * 14 + R(0, 8), DRUM_CH)
                hat_on = op = False
            if (hat_on or op) and not (crash_now and s == 0):      # niente hi-hat chiuso insieme al crash
                hv = (75 + R(0, 20)) if energy else (62 + R(0, 14))
                if hat_on: hv += {2: 18, 3: -28}.get(P['hat'][p], 0)    # 2 = accento, 3 = ghost
                hv += 6 if s == 0 else (3 if s % 8 == 0 else 0)          # accento naturale sul 1 e sul 3
                hv = min(hv, 105)                                          # le fonti: 65-95 normale, 100+ solo accenti
                if hv:
                    _note(ev, tick + sw, (TICKS_BEAT // 2) if op else q // 2, GM_HAT_OPEN if op else g.get('hat_note', GM_HAT_CLOSED), min(110, hv + (15 if op else 0)), DRUM_CH)
                    if g.get('pedal_hat') and s % 8 == 4 and not op: _note(ev, tick, q // 2, 44, 52 + R(0, 14), DRUM_CH)      # jazz: hi-hat col pedale su 2 e 4
                    if g.get('hat_sub') and not op and random.random() < 0.35:     # stutter 1/32 (hyperpop)
                        _note(ev, tick + sw + q // 2, q // 4, GM_HAT_CLOSED, max(20, hv - 18), DRUM_CH)
            # SNARE / CLAP / ROLL / FILL
            if in_roll:
                if s % roll_skip == 0:
                    _note(ev, tick, q // 2, GM_SNARE, 55 + int(roll_amp * (rr * L + s) / (N * L)), DRUM_CH)
                if g.get('roll32') and rr == N - 1 and s >= (pause_from - 4 if pause_from is not None else L - 4) and (pause_from is None or s < pause_from):   # ultima battuta della rullata: 1/32 (un beat prima se c'e' la pausa)
                    _note(ev, tick + q // 2, q // 4, GM_SNARE, 70 + R(0, 30), DRUM_CH)
            elif fill_bar and s >= L - 4:
                _note(ev, tick, q // 2, GM_SNARE if s % 2 == 0 else GM_TOM_HIGH, 70 + (s - (L - 4)) * 15, DRUM_CH)
            elif 'clap' in layers and s not in fill_set:
                if P['snare'][(p - sn_shift) % 16]: _note(ev, tick + sw + lazy, q // 2, g.get('snare_note', GM_SNARE), (90 if roll_any else 105) + R(0, 10), DRUM_CH)
                elif P['ghost'][p] and random.random() < g.get('ghost_p', 0.65): _note(ev, tick + sw, q // 2, GM_SNARE, R(*g.get('ghost_vel', (36, 50))), DRUM_CH)
                if P['clap'][p]: _note(ev, tick + sw + lazy, q // 2, GM_CLAP, 90 + R(0, 10), DRUM_CH)
            # PERCUSSIONI
            if 'perc' in layers and not in_roll and not (fill_bar and s >= L - 4) and s not in fill_set:
                if P['perc'][p]: _note(ev, tick + sw, q // 2, g.get('perc_note', GM_RIMSHOT), 55 + R(0, 30), DRUM_CH)
                if s % 2 == 1 and random.random() < 0.15 and not g.get('perc_layers'):
                    _note(ev, tick + sw, q // 2, GM_RIMSHOT if random.random() < 0.5 else GM_TOM_HIGH, 50 + R(0, 40), DRUM_CH)
                for _nm, _pits, _pr, _vl, _of in g.get('perc_layers', ()):      # voci di percussione indipendenti, ognuna col suo pattern e il suo micro-offset
                    if random.random() < _pr[p]:
                        _note(ev, max(0, tick + sw + max(-10, min(30, int(random.gauss(_of[0], _of[1]))))), q // 2, random.choice(_pits), R(*_vl), DRUM_CH)
        for s_, pch, v in tfill:
            _note(ev, base + s_ * q, q // 2, pch, min(127, int(v * (1.0 if big else 0.8)) + R(0, 6)), DRUM_CH)
    return ev

# ================= GENERAZIONE MINIMAL (3 TRACCE: Bass / Synth / Drums) =================

def _bar_pools(notes):
    """Note del MIDI originale raggruppate per battuta (incluse quelle che ci passano sopra)."""
    q, bt = TICKS_BEAT // 4, 4 * TICKS_BEAT
    pools = {}
    for n in notes:
        st = int(round(n['tick'] / q)) * q
        en = st + max(q, int(round(n['dur'] / q)) * q)
        b0 = st // bt
        for b in range(b0, min((en - 1) // bt, b0 + 7) + 1):
            pools.setdefault(b, []).append((st, en, n['pitch']))
    return pools, min(pools), max(pools)

def _pool_at(pools, first, last, ob):
    b = ob
    for _ in range(last - first + 1):
        if pools.get(b): return b, pools[b]
        b = b - 1 if b > first else last
    return ob, []

# Basso e kick come composito (DeSantis, "Bass Lines and Kick Drums as a Single Composite"): il basso ritmico non resta acceso sopra un colpo di kick che non e' il suo attacco,
# cosi' il low-end e' una sola linea pulita. Stili con note lunghe per natura (808, sub, reese, walking) restano liberi. Regola scelta senza dati di sovrapposizione reali (nei MIDI dell'utente ci sono solo le distribuzioni, non l'incrocio kick-basso).
BK_FREE_STYLES = {'long', 'reese', 'dubsub', 'wobble', 'logdrum', 'walk'}
BK_GAP = 10          # tick di silenzio tra la fine del basso e il kick
BK_MIN_BODY = 30     # un kick entro questi tick dall'attacco del basso e' considerato simultaneo (la nota non si taglia)

def _bass_kick_composite(g, tracks, key):
    """Accorcia le note di tracks[key] che attraversano un kick (solo per i generi con regola stretta). Ritorna il numero di note accorciate."""
    if g.get('bass_style') in BK_FREE_STYLES or not tracks.get(key) or not tracks.get('drums'): return 0
    kicks = sorted(e['tick'] for e in tracks['drums'] if e['type'] == 'on' and e['pitch'] == GM_KICK)
    if not kicks: return 0
    open_on, cut = {}, 0
    for e in sorted(tracks[key], key=lambda x: (x['tick'], x['type'] != 'off')):
        k = (e.get('channel', 0), e['pitch'])
        if e['type'] == 'on': open_on.setdefault(k, []).append(e['tick']); continue
        lst = open_on.get(k)
        if not lst: continue
        start = lst.pop(0)
        i = bisect.bisect_right(kicks, start + BK_MIN_BODY)
        if i < len(kicks) and kicks[i] < e['tick']:
            e['tick'] = max(start + 1, kicks[i] - BK_GAP); cut += 1
    return cut


def _finalize_tracks(tracks, g, seed, split_drums=False):
    """Coda comune delle tre generazioni: tempo libero, umanizzazione e (se richiesto) batteria divisa per strumento. Ordine invariato."""
    if g.get('free_time'): _free_time(tracks, g['free_time'])
    if g.get('human') and g.get('humanize', True): _humanize(tracks, g['human'], seed)
    if split_drums and 'drums' in tracks: tracks = split_drum_track(tracks)
    return tracks

# ================= BRANO SIMILE: analisi di un MIDI in un "profilo" =================
# La logica e' quella della trascrizione audio->MIDI (griglia a sedicesimi, correzione di fase della griglia, strumenti separati), ma tutta con regole e statistica, senza reti neurali.
# Da un MIDI (anche trascritto da MuScriptor) ricava BPM, tonalita', accordi per battuta, pattern di batteria e basso su 16 passi e struttura; il motore li usa per un brano nuovo.
_KS_MAJ = (6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88)
_KS_MIN = (6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17)
_P_KICK, _P_SNARE, _P_CLAP, _P_HAT, _P_OPEN, _P_CRASH = (35, 36), (38, 40), (39,), (42, 44), (46,), (49, 51, 52, 55, 57)


def _corr(a, b):
    n = len(a); ma, mb = sum(a) / n, sum(b) / n
    num = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    den = math.sqrt(sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b))
    return num / den if den else 0.0


def _read_midi_notes(data):
    """Note (inizio, fine, altezza, velocity, canale, traccia, nome) di un MIDI, ticks per beat e BPM (primo cambio di tempo, 120 se assente)."""
    mid = mido.MidiFile(file=io.BytesIO(data))
    tpb, bpm, notes = mid.ticks_per_beat, None, []
    for ti, tr in enumerate(mid.tracks):
        tick, on, name = 0, {}, ''
        for e in tr:
            tick += e.time
            if e.type == 'track_name': name = e.name
            elif e.type == 'set_tempo' and bpm is None: bpm = 60e6 / e.tempo
            elif e.type == 'note_on' and e.velocity > 0: on.setdefault((e.channel, e.note), []).append((tick, e.velocity))
            elif e.type in ('note_off', 'note_on'):
                lst = on.get((e.channel, e.note))
                if lst:
                    st0, v = lst.pop(0); notes.append((st0, max(tick, st0 + 1), e.note, v, e.channel, ti, name))
    return tpb, bpm or 120.0, sorted(notes)


def _grid_phase(kick_steps, snare_steps):
    """Di quanti sedicesimi (0-15) e' sfasata la griglia: il kick deve cadere su 0/8 e 4/12 e il rullante o clap su 4/12. kick_steps e snare_steps: Counter passo (0-15) -> colpi."""
    wk, ws = {0: 3, 8: 2, 4: 2, 12: 2}, {4: 3, 12: 3}
    if not (kick_steps or snare_steps): return 0
    return max(range(16), key=lambda sh: (sum(c * wk.get((p - sh) % 16, 0) for p, c in kick_steps.items()) + sum(c * ws.get((p - sh) % 16, 0) for p, c in snare_steps.items()), -sh))


def analyze_midi_profile(data):
    """Profilo di un MIDI: fase della griglia, tonalita' e modo, giri di accordi, pattern di batteria e basso su 16 passi, struttura a blocchi di 8 battute."""
    tpb, bpm, notes = _read_midi_notes(data)
    if not notes: raise ValueError("Il MIDI non contiene note.")
    step, bar = tpb / 4.0, tpb * 4.0
    st16 = lambda t: int(round((t % bar) / step)) % 16
    # 1) fase: di quanti sedicesimi la griglia e' sfasata (kick e rullante devono cadere su 0/8 e 4/12)
    dr0 = [n for n in notes if n[4] == 9]
    kk, ss = Counter(st16(n[0]) for n in dr0 if n[2] in _P_KICK), Counter(st16(n[0]) for n in dr0 if n[2] in _P_SNARE + _P_CLAP)
    shift = _grid_phase(kk, ss)
    sh_t = shift * step
    notes = [(a - sh_t, b - sh_t, p, v, ch, ti, nm) for a, b, p, v, ch, ti, nm in notes if a - sh_t >= 0]
    drums = [n for n in notes if n[4] == 9]
    pitched = [n for n in notes if n[4] != 9]
    nbars = int(max(n[0] for n in notes) // bar) + 1
    # 2) ruoli degli strumenti melodici: basso (registro piu' basso), armonia (note simultanee), lead (monofonico)
    groups = {}
    for n in pitched: groups.setdefault((n[5], n[4]), []).append(n)
    info = []
    for key, ns in groups.items():
        if len(ns) < 8: continue
        pit = sorted(x[2] for x in ns); onsets = Counter(round(x[0]) for x in ns)
        info.append({'ns': ns, 'med': pit[len(pit) // 2], 'poly': len(ns) / len(onsets), 'dur': sum(x[1] - x[0] for x in ns) / len(ns), 'name': ns[0][6]})
    bass_g = None
    if info:
        cand = min(info, key=lambda d: d['med'])
        if cand['med'] < 55 or 'bass' in cand['name'].lower(): bass_g = cand
    harm = [d for d in info if d is not bass_g and d['poly'] >= 1.6]
    lead = [d for d in info if d is not bass_g and d['poly'] < 1.6]
    bass_n = bass_g['ns'] if bass_g else []
    harm_n = [n for d in harm for n in d['ns']]; lead_n = [n for d in lead for n in d['ns']]
    # 3) tonalita' e modo (Krumhansl-Schmuckler pesata sulla durata; il basso conta di piu'; la tonica segue il basso se e' quasi una nota sola)
    w = [0.0] * 12
    for a, b, p, v, ch, ti, nm in pitched: w[p % 12] += min(b - a, tpb * 2) * (1.5 if (bass_g and (ti, ch) == (bass_n[0][5], bass_n[0][4])) else 1.0)
    tot = sum(w) or 1.0
    best = max(((_corr(w, [(_KS_MIN if m == 'min' else _KS_MAJ)[(i - t) % 12] for i in range(12)]), t, m) for t in range(12) for m in ('min', 'maj')))
    tonic, mode = best[1], best[2]
    bw = [0.0] * 12
    for a, b, p, v, ch, ti, nm in bass_n: bw[p % 12] += min(b - a, tpb * 2)
    btot = sum(bw)
    if btot and max(bw) / btot >= 0.6:
        tonic = bw.index(max(bw))
        w3m, w3M = w[(tonic + 3) % 12], w[(tonic + 4) % 12]
        mode = 'min' if (w3m + w3M) < 0.03 * tot or w3m >= w3M else 'maj'      # terza assente (basso a pedale): modo ambiguo, si sceglie il minore
    iv = SCALES['Minore naturale' if mode == 'min' else 'Maggiore']
    pedal = bool(btot and bw[tonic] / btot >= 0.85)
    # 4) accordi per battuta (triade che meglio spiega le note della battuta, con peso alle note del basso) -> grado nella tonalita'
    bar_w = [[0.0] * 12 for _ in range(nbars)]; bar_b = [[0.0] * 12 for _ in range(nbars)]
    for a, b, p, v, ch, ti, nm in pitched:
        is_b = bool(bass_g and (ti, ch) == (bass_n[0][5], bass_n[0][4]))
        for k in range(int(a // bar), min(nbars, int(b // bar) + 1)):
            ov = min(b, (k + 1) * bar) - max(a, k * bar)
            if ov > 0:
                bar_w[k][p % 12] += ov * (1.5 if is_b else 1.0)
                if is_b: bar_b[k][p % 12] += ov
    QUAL = ((0, 4, 7), (0, 3, 7), (0, 3, 6))
    degs = []
    for k in range(nbars):
        t_ = sum(bar_w[k]); tb = sum(bar_b[k])
        if t_ <= 0: degs.append(None); continue
        bestc = None
        for r in range(12):
            for q in QUAL:
                cs = sum(bar_w[k][(r + i) % 12] for i in q) / t_
                sc = cs - 0.6 * (1 - cs) + (0.8 * bar_b[k][r] / tb if tb else 0)
                if bestc is None or sc > bestc[0]: bestc = (sc, r)
        rel = (bestc[1] - tonic) % 12
        degs.append(min(range(7), key=lambda i: (min((rel - iv[i]) % 12, (iv[i] - rel) % 12), i)))
    moving = [k for k in range(nbars) if degs[k] not in (None, 0) and sum(bar_b[k]) > 0]
    if moving: pedal = sum(1 for k in moving if bar_b[k].index(max(bar_b[k])) == tonic) / len(moving) >= 0.6      # basso fermo sulla tonica mentre gli accordi cambiano
    # 5) pattern di batteria e basso su 16 passi (sulle battute con kick: il groove vero, non l'introduzione)
    kick_bars = sorted({int(n[0] // bar) for n in drums if n[2] in _P_KICK})
    base_bars = set(kick_bars or {int(n[0] // bar) for n in drums} or range(nbars))
    nb = max(1, len(base_bars))

    def prob(ns, pitches=None):
        hit = set((int(n[0] // bar), st16(n[0])) for n in ns if (pitches is None or n[2] in pitches) and int(n[0] // bar) in base_bars)
        c = [0] * 16
        for _k, sp in hit: c[sp] += 1
        return [x / nb for x in c]
    thr = lambda pr, t: [1 if x >= t else 0 for x in pr]
    p_kick, p_snare, p_clap, p_hat = prob(drums, _P_KICK), prob(drums, _P_SNARE), prob(drums, _P_CLAP), prob(drums, _P_HAT)
    main_p = _P_KICK + _P_SNARE + _P_CLAP + _P_HAT + _P_OPEN + _P_CRASH
    p_perc = prob([n for n in drums if n[2] not in main_p])
    bass_cnt = Counter(int(n[0] // bar) for n in bass_n)
    bass_bars = [k for k, c in bass_cnt.items() if c >= 4]
    bb = max(1, len(bass_bars))
    hit_b = set((int(n[0] // bar), st16(n[0])) for n in bass_n if int(n[0] // bar) in set(bass_bars))
    p_bass = [0.0] * 16
    for _k, sp in hit_b: p_bass[sp] += 1.0 / bb
    bass_pat = thr(p_bass, 0.4)
    if not any(bass_pat) and any(p_bass): bass_pat[p_bass.index(max(p_bass))] = 1
    opb = (len(bass_n) / bb) if bass_n else 0
    off_share = sum(p_bass[i] for i in (2, 6, 10, 14)) / (sum(p_bass) or 1)
    bass_style = 'rolling' if opb >= 11 else ('offbeat' if bass_n and off_share >= 0.7 and opb <= 6 else None)
    # 6) giri di accordi: le due sequenze di 4 battute (allineate alle 4 battute) piu' frequenti nelle battute con groove
    seqs = []
    for k0 in range(0, nbars - 3, 4):
        win = degs[k0:k0 + 4]
        if None in win: continue
        if kick_bars and sum(1 for k in range(k0, k0 + 4) if k in set(kick_bars)) < 3: continue
        seqs.append(tuple(win))
    cnt = Counter(seqs); order = sorted(cnt, key=lambda x: (-cnt[x], seqs.index(x)))
    loop_a = list(order[0]) if order else [0, 0, 0, 0]
    loop_b = list(order[1]) if len(order) > 1 else list(loop_a)
    # 7) struttura: finestre di 8 battute con gli strati presenti; finestre uguali consecutive si fondono in una sezione
    def present(ns, k0, k1, pitches=None):
        return sum(1 for n in ns if k0 <= int(n[0] // bar) < k1 and (pitches is None or n[2] in pitches))
    raw = []
    for k0 in range(0, nbars, 8):
        k1 = min(nbars, k0 + 8); ln = k1 - k0
        if ln < 4 and raw: raw[-1][1] += ln; continue
        stc, acc = set(), set()
        if present(drums, k0, k1, _P_KICK) >= ln * 0.5: stc.add('kick')
        if present(bass_n, k0, k1) >= ln * 0.75: stc.add('bass')
        hn = [n for n in harm_n if k0 <= int(n[0] // bar) < k1]
        if len(hn) >= ln * 0.75:
            md = sum(n[1] - n[0] for n in hn) / len(hn)
            stc.add('pad' if md >= tpb else ('arp' if len(hn) >= ln * 8 else 'chords'))
        if present(lead_n, k0, k1) >= ln * 0.5: stc.add('lead')
        if present(drums, k0, k1, _P_HAT) >= ln: acc.add('hat')
        if present(drums, k0, k1, _P_SNARE + _P_CLAP) >= ln * 0.5: acc.add('clap')
        if present(drums, k0, k1, _P_OPEN) >= ln * 0.4: acc.add('open')
        if present([n for n in drums if n[2] not in main_p], k0, k1) >= ln * 0.4: acc.add('perc')
        raw.append([k0, ln, stc, acc])
    wins = []
    for i, (k0, ln, stc, acc) in enumerate(raw):
        near = [raw[j][3] for j in (i - 1, i, i + 1) if 0 <= j < len(raw)]
        ly = set(stc)
        for a in ('hat', 'clap', 'open', 'perc'):
            if sum(1 for x in near if a in x) * 2 > len(near) and (a == 'hat' or 'kick' in stc): ly.add(a)      # accessori: maggioranza su 3 finestre; clap, open e perc solo dove c'e' il kick
        wins.append([k0, ln, frozenset(ly)])
    while wins and not wins[-1][2]: wins.pop()                  # finestre finali senza note (coda silenziosa)
    secs = []
    for k0, ln, ly in wins:
        ly = ly or frozenset({'pad'})                            # finestra vuota in mezzo al brano: solo atmosfera
        if secs and secs[-1][1] == ly: secs[-1][0] += ln
        else: secs.append([ln, ly])
    timeline = [(f"Prof {i + 1}", ((ln + 2) // 4) * 4 or 4, ly) for i, (ln, ly) in enumerate(secs)]
    return {'bpm': bpm, 'phase_shift': shift, 'tonic': tonic, 'mode': mode, 'scale': 'Minore naturale' if mode == 'min' else 'Maggiore', 'pedal': pedal,
            'loops': (loop_a, loop_b), 'chord_seq': degs, 'kick': thr(p_kick, 0.5), 'snare': thr(p_snare, 0.3), 'clap': thr(p_clap, 0.3), 'hat': thr(p_hat, 0.3),
            'perc': thr(p_perc, 0.35), 'bass': bass_pat, 'bass_style': bass_style, 'timeline': timeline, 'bars': sum(b for _n, b, _l in timeline), 'nbars': nbars,
            'roles': {'bass': bass_g['name'] if bass_g else None, 'harmony': [d['name'] for d in harm], 'lead': [d['name'] for d in lead], 'bass_notes_bar': round(opb, 1)},
            'steps': {'kick': p_kick, 'snare': p_snare, 'clap': p_clap, 'hat': p_hat, 'bass': p_bass}}


def audio_to_virtual_midi(y, sr):
    """Audio -> MIDI virtuale con solo DSP (librosa): tempo e griglia a sedicesimi (retta ai minimi quadrati sui battiti, come fa MuScriptor), attacchi di kick, rullante/clap e hi-hat per banda di frequenza
    sull'onda percussiva, note di basso dal CQT dopo il transiente del kick e accordi per battuta dal cromagramma. Il MIDI cosi' ottenuto va poi in analyze_midi_profile.
    Limiti: niente melodia (lead), il basso e' approssimato, i brani con tempo variabile funzionano male."""
    import numpy as np
    import librosa
    y = np.asarray(y, dtype=np.float32)
    if y.ndim > 1: y = y.mean(axis=0)
    y = y[: int(sr * 600)]
    if len(y) < sr * 8: raise ValueError("Audio troppo corto (servono almeno 8 secondi).")
    hop, n_fft = 512, 1024
    onset_env = librosa.onset.onset_strength(y=y, sr=sr, hop_length=hop)
    _t, beats = librosa.beat.beat_track(onset_envelope=onset_env, sr=sr, hop_length=hop, start_bpm=128.0, tightness=120)
    bt = librosa.frames_to_time(beats, sr=sr, hop_length=hop)
    if len(bt) < 8: raise ValueError("Battiti non rilevati: serve un brano con un ritmo regolare.")
    period, t0 = np.polyfit(np.arange(len(bt)), bt, 1)                    # tempo costante: retta ai minimi quadrati sui battiti
    bpm = 60.0 / float(period)
    while bpm < 90: bpm, period = bpm * 2, period / 2
    while bpm > 180: bpm, period = bpm / 2, period * 2
    dur = len(y) / sr; fps = sr / hop                                       # frame al secondo
    env_t = np.arange(len(onset_env)) / fps
    best_sc = None                                                          # la griglia di battiti che cade sugli attacchi piu' forti (corregge il piccolo errore di tempo, che in un brano lungo farebbe scivolare la griglia)
    for bpm_c in bpm * (1 + np.linspace(-0.03, 0.03, 121)):
        per = 60.0 / bpm_c
        for off in np.linspace(0, per, 24, endpoint=False):
            tt = np.arange(off, dur - 0.05, per)
            sc = float(np.interp(tt, env_t, onset_env).mean())
            if best_sc is None or sc > best_sc[0]: best_sc = (sc, bpm_c, off)
    bpm, period, t0 = best_sc[1], 60.0 / best_sc[1], best_sc[2]
    stp = float(period) / 4.0                                               # durata di un sedicesimo in secondi
    g0 = float(t0) - math.floor(float(t0) / stp) * stp
    nstep = int((dur - g0) / stp)
    S = np.abs(librosa.stft(y, n_fft=n_fft, hop_length=hop))
    Hs, P = librosa.decompose.hpss(S)                                       # Hs = parte armonica, P = parte percussiva
    fr = librosa.fft_frequencies(sr=sr, n_fft=n_fft)
    band = lambda lo, hi: P[(fr >= lo) & (fr < hi)].sum(axis=0)
    flux = lambda e: np.maximum(0, np.diff(e, prepend=e[0]))
    F = {'kick': flux(band(30, 120)), 'snare': flux(band(1500, 5000)), 'hat': flux(band(7000, sr / 2 - 1))}
    nfr = len(F['kick'])

    def hits(f, thr_k=0.2):
        """Passi della griglia con un attacco: il picco sul passo deve superare di 3 volte il livello tra un passo e l'altro (assenza di strumento = nessun colpo)."""
        on = np.zeros(nstep); off = np.zeros(nstep)
        for j in range(nstep):
            c = int(round((g0 + j * stp) * fps)); m = int(round((g0 + (j + 0.5) * stp) * fps))
            if c + 3 >= nfr or m + 2 >= nfr: break
            on[j] = f[max(0, c - 1):c + 3].max(); off[j] = f[max(0, m - 1):m + 2].mean()
        base = np.median(off) + 1e-9
        thr = max(3.0 * base, thr_k * np.percentile(on, 98))
        return on >= thr
    H = {k: hits(F[k], 0.12 if k == 'hat' else 0.2) for k in F}
    kk = Counter(j % 16 for j in np.nonzero(H['kick'])[0]); ss = Counter(j % 16 for j in np.nonzero(H['snare'])[0])
    sn_tot = sum(ss.values())
    top2 = sorted(ss.values(), reverse=True)[:2]
    sn_ok = sn_tot >= 0.25 * nstep / 16 and len(top2) == 2 and sum(top2) >= 0.6 * sn_tot and any(abs(a - b) % 16 == 8 for a in ss for b in ss if ss[a] == top2[0] and ss[b] == top2[1])
    if not sn_ok: ss = Counter()                                            # rullante sparso o troppo raro: probabili falsi colpi (campane, armonici), la fase si decide col solo kick
    sh = _grid_phase(kk, ss)                                                # l'inizio battuta e' dove cadono kick e rullante
    j0 = sh
    nbar = (nstep - j0) // 16
    if nbar < 4: raise ValueError("Brano troppo corto per l'analisi (servono almeno 4 battute).")
    # basso: CQT (C1-B3) nella parte del passo dopo il transiente del kick; accordi: cromagramma C3-B6 per battuta
    C = np.abs(librosa.cqt(y, sr=sr, hop_length=hop, fmin=librosa.note_to_hz('C1'), n_bins=84, bins_per_octave=12))
    nc = C.shape[1]
    def seg(j, a, b):
        i0 = int((g0 + (j + a) * stp) * fps); i1 = max(i0 + 1, int((g0 + (j + b) * stp) * fps)); return max(0, min(i0, nc - 1)), min(nc, i1)
    bass_e = np.zeros(nstep); bass_p = np.zeros(nstep, dtype=int); bass_rise = np.zeros(nstep); bass_chg = np.zeros(nstep, dtype=bool)
    for j in range(nstep):
        i0, i1 = seg(j, 0.45, 0.95)
        if i1 <= i0: continue
        v = C[:36, i0:i1].mean(axis=1); bass_p[j] = int(v.argmax()); bass_e[j] = v.max() if v.max() >= 2.0 * (np.median(v) + 1e-9) else 0.0
        a0, a1 = seg(j, 0.20, 0.50); ve = C[:36, a0:max(a0 + 1, a1)].mean(axis=1)
        if j > 0:
            pj, pe = seg(j - 1, 0.60, 0.95); e_prev = C[:36, pj:max(pj + 1, pe)].mean(axis=1).max()
            bass_rise[j] = ve.max() / (e_prev + 1e-9)
            bass_chg[j] = int(ve.argmax()) != bass_p[j - 1] and ve[int(ve.argmax())] > 1.3 * ve[bass_p[j - 1]]      # il basso cambia nota
    bthr = 0.25 * np.percentile(bass_e[bass_e > 0], 95) if np.any(bass_e > 0) else 1e9
    bass_notes = []                                                         # (passo, passi di durata, altezza)
    kick_zone = np.zeros(nstep, dtype=int)
    for jj in np.nonzero(H['kick'])[0]:
        kick_zone[jj] = 2; kick_zone[jj + 1: jj + 3] = np.maximum(kick_zone[jj + 1: jj + 3], 1)      # 2 = passo del kick, 1 = i due passi dopo
    def attack(j):
        if kick_zone[j] == 2: return False                                  # sul passo del kick non si distingue il basso: nessun attacco
        r = bass_rise[j] > (1.4 if kick_zone[j] == 1 else 1.15) or bass_chg[j]
        return bool(j == 0 or (bass_e[j - 1] < bthr and kick_zone[j] == 0) or r)
    j = 0
    while j < nstep:
        if bass_e[j] >= bthr and attack(j):
            k = j + 1
            while k < nstep and bass_e[k] >= bthr and not attack(k): k += 1
            bass_notes.append((j, k - j, 24 + bass_p[j])); j = k
        else: j += 1
    pcw = []; hen = []
    for k in range(nbar):
        i0, i1 = seg(j0 + 16 * k, 0.0, 16.0); blk = C[24:72, i0:max(i0 + 1, i1)]
        pcw.append(blk.mean(axis=1).reshape(4, 12).sum(axis=0)); hen.append(float(blk.mean()))
    mid_b = (fr >= 300) & (fr < 2000)                                       # armonia presente se in questa banda domina la parte armonica su quella percussiva
    hmid, pmid = Hs[mid_b].sum(axis=0), P[mid_b].sum(axis=0)
    hfrac = []
    for k in range(nbar):
        i0, i1 = seg(j0 + 16 * k, 0.0, 16.0); i1 = max(i0 + 1, i1)
        hfrac.append(float(hmid[i0:i1].sum() / (hmid[i0:i1].sum() + pmid[i0:i1].sum() + 1e-9)))
    TB = 480
    mid = mido.MidiFile(ticks_per_beat=TB)
    t0m = mido.MidiTrack(); t0m.append(mido.MetaMessage('set_tempo', tempo=mido.bpm2tempo(bpm), time=0)); mid.tracks.append(t0m)
    def track(name, ch, evs):
        t = mido.MidiTrack(); t.append(mido.MetaMessage('track_name', name=name, time=0)); msgs = []
        for tick, dtk, note in evs:
            msgs.append((tick, 1, mido.Message('note_on', channel=ch, note=note, velocity=100))); msgs.append((tick + dtk, 0, mido.Message('note_off', channel=ch, note=note, velocity=0)))
        last = 0
        for tick, _o, m in sorted(msgs, key=lambda x: (x[0], x[1])): t.append(m.copy(time=tick - last)); last = tick
        mid.tracks.append(t)
    dr = []
    for key, pit in (('kick', 36), ('snare', 39), ('hat', 42)):
        dr += [((j - j0) * TB // 4, TB // 8, pit) for j in np.nonzero(H[key])[0] if j >= j0]
    track('drums', 9, dr)
    track('bass', 0, [((j - j0) * TB // 4, n * TB // 4 - 10, pt) for j, n, pt in bass_notes if j >= j0])
    ch = []
    for k in range(nbar):
        if hfrac[k] < 0.6: continue
        w = pcw[k]; top = [pc for pc in np.argsort(-w)[:4] if w[pc] >= 0.45 * w.max()]
        ch += [(k * 4 * TB, 4 * TB - 10, 60 + int(pc)) for pc in top]
    track('harmony', 1, ch)
    import io as _io
    buf = _io.BytesIO(); mid.save(file=buf)
    return buf.getvalue(), {'bpm': bpm, 'phase_shift_steps': sh, 'bars': nbar, 'hits': {k: int(H[k].sum()) for k in H}, 'bass_notes': len(bass_notes)}


AUDIO_EXT = ('.wav', '.mp3', '.flac', '.ogg', '.m4a')


def profile_from_upload(name, data):
    """Profilo da un file caricato: un MIDI si analizza direttamente, un audio passa prima dall'analisi DSP (MIDI virtuale)."""
    if name.lower().endswith(AUDIO_EXT):
        try: import librosa
        except ImportError: raise ValueError("Per analizzare un audio serve la libreria librosa (aggiungila a requirements.txt).")
        y, sr = librosa.load(io.BytesIO(data), sr=22050, mono=True, duration=600)
        vm, info = audio_to_virtual_midi(y, sr)
        p = analyze_midi_profile(vm); p['from_audio'] = info
        return p
    return analyze_midi_profile(data)


def profile_genre(base, p):
    """Genere 'simile': parte dal genere scelto (stile, suoni, regole) e ne sostituisce BPM, pattern, giri di accordi e struttura con quelli del profilo."""
    g = dict(base)
    g.update(bpm_default=int(round(p['bpm'])), bars_default=p['bars'], timeline=list(p['timeline']), kick=list(p['kick']), snare=list(p['snare']), clap=list(p['clap']),
             hat=list(p['hat']) if any(p['hat']) else list(base['hat']), bass=list(p['bass']) if any(p['bass']) else list(base['bass']), ghost=[0] * 16, perc=list(p['perc']), perc_note=GM_RIMSHOT,
             fixed_loops=(list(p['loops'][0]), list(p['loops'][1])), profile_fixed=True, melodic_loops=0, bass_pedal=1 if p['pedal'] else 0, swing=0.0)
    if p['bass_style']: g['bass_style'] = p['bass_style']
    for k in ('meter', 'meter_sections', 'tempo_plan'): g.pop(k, None)      # il profilo e' in 4/4 a tempo costante
    return g


def profile_summary(p):
    """Righe di testo che riassumono cosa e' stato capito dal MIDI."""
    f = lambda v: ''.join('x' if x else '.' for x in v)
    deg = lambda l: ' '.join(('I', 'II', 'III', 'IV', 'V', 'VI', 'VII')[d] for d in l)
    return [f"Tempo: {p['bpm']:.1f} BPM | tonalita': {NOTE_NAMES[p['tonic']]} {'minore' if p['mode'] == 'min' else 'maggiore'} | griglia spostata di {p['phase_shift']} sedicesimi",
            f"Giro A: {deg(p['loops'][0])} | giro B: {deg(p['loops'][1])}" + (" | basso a pedale sulla tonica" if p['pedal'] else ""),
            f"Kick   {f(p['kick'])}", f"Snare  {f(p['snare'])}", f"Clap   {f(p['clap'])}", f"Hat    {f(p['hat'])}", f"Basso  {f(p['bass'])} ({p['roles']['bass_notes_bar']} note per battuta)",
            f"Ruoli: basso = {p['roles']['bass']} | armonia = {', '.join(p['roles']['harmony']) or '-'} | lead = {', '.join(p['roles']['lead']) or '-'}",
            *(["Analisi audio sperimentale (solo DSP): tempo e griglia sono affidabili, basso e struttura meno; controlla il profilo prima di generare."] if p.get('from_audio') else []),
            "Struttura: " + ' | '.join(f"{b} battute: {'+'.join(sorted(l))}" for _n, b, l in p['timeline'])]


def generate_like(base_g, profile, seed, split_drums=True, **flags):
    """Brano nuovo dal profilo di un MIDI: stesso BPM, tonalita', giri di accordi, groove e struttura; il resto (melodie, variazioni) lo genera il motore col seed."""
    g = dict(profile_genre(base_g, profile), **flags)
    dna = (profile['tonic'], SCALES[profile['scale']])
    return g, dna, generate_from_scratch(g, dna, profile['bars'], seed, split_drums)



def generate_minimal(notes_data, g, submode, bars, seed, dna=None):
    """extract  = REMIX: riarrangia il MIDI originale (stesse armonie/melodia) sul groove del genere.
       generate = NUOVO TEMA: compone basso e motivo nuovi usando le note (pesate) del MIDI originale.
       Sempre 3 tracce: bass, arp (Synth), drums."""
    random.seed(seed)
    g = vary_genre(g, seed, g.get('_name'))
    bars, sections = compute_structure(bars, g.get('timeline'), seed)
    secmap = section_map(sections, bars)
    q, bt = TICKS_BEAT // 4, 4 * TICKS_BEAT
    root, scale = dna or extract_dna(notes_data)
    n = len(scale)
    remix = (submode == 'extract') and bool(notes_data)
    bm = plan_meter(g, bars, not remix, seed)
    tracks = {'bass': [], 'arp': [], 'drums': build_drum_events(g, secmap, bm)}
    bass_gap = _gaps([s for s in range(16) if g['bass'][s]]) if any(g['bass']) else {}

    if remix:
        pools, first_b, last_b = _bar_pools(notes_data)
        loop_bars = last_b - first_b + 1
    else:
        counts = Counter(p['pitch'] % 12 for p in notes_data)
        w = [counts.get((root + i) % 12, 0) + 0.5 for i in scale]
        if not notes_data: w[0] += 2      # da zero: la tonica pesa di più
        pick = lambda: random.choices(range(n), weights=w)[0]
        motif = [pick() if random.random() < g['arp_density'] else None for _ in range(16)]
        while sum(x is not None for x in motif) < 3:      # generi quasi senza densità: il tema deve avere note
            motif[random.randrange(16)] = pick()
        m_cur = motif
        bass_prog = [0, random.choice([0, pick()]), pick(), pick()]
        loops_ = None if random.random() < 0.15 else (_L_MAJOR if 4 in scale[:3] else _L_MINOR.get(g.get('_name')))
        if loops_:      # giro tipico del genere; fra i giri preferisce quelli che usano i gradi piu' presenti nel MIDI originale
            bass_prog = list(random.choices(loops_, weights=[sum(w[d % n] for d in lp) + 0.1 for lp in loops_])[0])
        mel_st = {'cur': None, 'tpl': _mel_template()}
    arp_counter = 0
    arp_base = random.choice([60, 67, 72])

    for bar, B in enumerate(secmap):
        layers, idx, length = B['layers'], B['idx'], B['length']
        bass_full, bass_soft = 'bass' in layers, 'bassl' in layers
        factor = max([SYN_FACTOR[t] for t in layers if t in SYN_FACTOR] or [0])
        if not (bass_full or bass_soft or factor or 'event' in layers): continue
        m = bm[bar]; base, L, pi, gst = m['start'], m['L'], m['idx'], set(m['gstarts'])
        ramp = idx / max(1, length - 1)
        if 'event' in layers:       # un suono isolato e piano in un punto a caso della battuta
            _note(tracks['arp'], base + random.randrange(L) * q, 2 * q, _pc_pitch((root + scale[random.randrange(n)]) % 12, arp_base), 32 + random.randint(0, 18), 1)
        roll_any, energy = bool(layers & {'roll', 'rolls'}), 'clap' in layers
        arp_vel = (62 + int(18 * ramp)) if roll_any else (72 if energy else 55)
        fb = _fade(B, 'bass')
        fs = max([_fade(B, FAMILY[t]) for t in layers if t in SYN_FACTOR] or [1.0])
        hit = 0
        if remix:
            ob, pool = _pool_at(pools, first_b, last_b, first_b + idx % loop_bars)
            bar_tones = sorted({_pc_pitch(p % 12, 60) for _s, _e, p in pool})
            tones = bar_tones + [t + 12 for t in bar_tones]
        elif bar % 4 == 0 and bar > 0:
            op = random.choice(['transpose', 'invert', 'drop'])
            if op == 'transpose': motif = [(x + 1) % n if x is not None else None for x in motif]; m_cur = motif
            elif op == 'invert': motif = list(reversed(motif)); m_cur = motif
            else: m_cur = [None if random.random() < 0.3 else x for x in motif]
        if not remix:       # melodia sul basso del momento: gradi congiunti e nota dell'accordo sui tempi forti, chiusura sulla fondamentale
            if bar % 4 == 0: mel_st['tpl'] = list(mel_st['real']) if (MOTIF_PHRASE_REUSE and (bar // 4) % 2 == 1 and mel_st.get('real')) else _mel_template(); mel_st['phrase_start'] = True
            bd = bass_prog[bar % 4] % n
            mel = _melody_bar([s_ for s_ in range(L) if m_cur[pi[s_]] is not None], gst | set(range(0, L, 4)), {bd, (bd + 2) % n, (bd + 4) % n}, bd, n, mel_st,
                              0 if bar % 4 < 2 else (1 if bar % 4 == 2 else 2))
            cbm = _corpus_bar(g, bar, n, {bd, (bd + 2) % n, (bd + 4) % n}, mel_st) if L == 16 else None
            mel_dur = {}
            if cbm is not None: mel, mel_dur = {s_: dg_ for s_, dg_, _d in cbm}, {s_: d_ for s_, _dg, d_ in cbm}

        for s in range(L):
            p = pi[s]
            tick = base + s * q
            sw = int(g['swing'] * q) if s % 2 == 1 else 0
            t_abs = (ob * bt + s * q) if remix else 0

            # BASSO (build-up: solo sui battiti; drop: pattern completo del genere)
            if g['bass'][p] and (bass_full or (bass_soft and s in gst)):
                if remix:
                    snd = [p for st, en, p in pool if st <= t_abs < en] or [p for _s, _e, p in pool]
                    pc = min(snd) % 12
                else:
                    pc = (root + scale[(bass_prog[bar % 4] if random.random() < 0.8 else pick()) % n]) % 12
                gap = bass_gap[p] if L == 16 else min(bass_gap[p], L - s)
                oc, dur, vx = _bass_shape(g.get('bass_style'), hit, gap, L - s, s); hit += 1
                _note(tracks['bass'], tick, dur * q - 15, _bass_pitch(pc) + oc, min(127, max(1, int(((95 if bass_full else 82) + (5 if s in gst else 0) + vx) * fb))), 0)

            # SYNTH / ARP
            av = int((arp_vel + random.randint(0, 8)) * fs)
            if not factor: continue
            if remix:
                onsets = [p for st, en, p in pool if st == t_abs]
                if onsets and random.random() < (1.0 if (roll_any or energy) else 0.6):
                    _note(tracks['arp'], tick + sw, q - 15, _fold(max(onsets)), av, 1)
                elif tones and random.random() < g['arp_density'] * 0.5 * factor:
                    _note(tracks['arp'], tick + sw, q - 15, tones[arp_counter % len(tones)], av, 1)
                    arp_counter += 1
            elif s in mel and random.random() < factor:
                dg = mel[s]
                _note(tracks['arp'], tick + sw, mel_dur.get(s, 1) * q - 20, _deg_pitch(root, scale, dg, arp_base), av, 1)

    tr_ = {k: v for k, v in tracks.items() if v}
    _bass_kick_composite(g, tr_, 'bass')
    tr_ = _finalize_tracks(tr_, g, seed)
    return tr_, root, scale

# ================= GENERAZIONE MULTITRACK =================

def _extract_instrument_header(track):
    header = []
    for msg in track:
        if msg.type in ('note_on', 'note_off'): break
        if msg.type == 'program_change':
            header.append({'type': 'program_change', 'program': msg.program})
        elif msg.type == 'control_change' and msg.control in (0, 32, 7, 10, 11, 91, 93):
            header.append({'type': 'control_change', 'control': msg.control, 'value': msg.value})
    return header

GM_PROGRAM_NAMES = ['Acoustic Grand Piano', 'Bright Acoustic Piano', 'Electric Grand Piano', 'Honky-tonk Piano', 'Electric Piano 1', 'Electric Piano 2', 'Harpsichord', 'Clavinet', 'Celesta', 'Glockenspiel', 'Music Box', 'Vibraphone', 'Marimba', 'Xylophone', 'Tubular Bells', 'Dulcimer', 'Drawbar Organ', 'Percussive Organ', 'Rock Organ', 'Church Organ', 'Reed Organ', 'Accordion', 'Harmonica', 'Tango Accordion', 'Acoustic Guitar (nylon)', 'Acoustic Guitar (steel)', 'Electric Guitar (jazz)', 'Electric Guitar (clean)', 'Electric Guitar (muted)', 'Overdriven Guitar', 'Distortion Guitar', 'Guitar Harmonics', 'Acoustic Bass', 'Electric Bass (finger)', 'Electric Bass (pick)', 'Fretless Bass', 'Slap Bass 1', 'Slap Bass 2', 'Synth Bass 1', 'Synth Bass 2', 'Violin', 'Viola', 'Cello', 'Contrabass', 'Tremolo Strings', 'Pizzicato Strings', 'Orchestral Harp', 'Timpani', 'String Ensemble 1', 'String Ensemble 2', 'Synth Strings 1', 'Synth Strings 2', 'Choir Aahs', 'Voice Oohs', 'Synth Voice', 'Orchestra Hit', 'Trumpet', 'Trombone', 'Tuba', 'Muted Trumpet', 'French Horn', 'Brass Section', 'Synth Brass 1', 'Synth Brass 2', 'Soprano Sax', 'Alto Sax', 'Tenor Sax', 'Baritone Sax', 'Oboe', 'English Horn', 'Bassoon', 'Clarinet', 'Piccolo', 'Flute', 'Recorder', 'Pan Flute', 'Blown Bottle', 'Shakuhachi', 'Whistle', 'Ocarina', 'Lead 1 (square)', 'Lead 2 (sawtooth)', 'Lead 3 (calliope)', 'Lead 4 (chiff)', 'Lead 5 (charang)', 'Lead 6 (voice)', 'Lead 7 (fifths)', 'Lead 8 (bass + lead)', 'Pad 1 (new age)', 'Pad 2 (warm)', 'Pad 3 (polysynth)', 'Pad 4 (choir)', 'Pad 5 (bowed)', 'Pad 6 (metallic)', 'Pad 7 (halo)', 'Pad 8 (sweep)', 'FX 1 (rain)', 'FX 2 (soundtrack)', 'FX 3 (crystal)', 'FX 4 (atmosphere)', 'FX 5 (brightness)', 'FX 6 (goblins)', 'FX 7 (echoes)', 'FX 8 (sci-fi)', 'Sitar', 'Banjo', 'Shamisen', 'Koto', 'Kalimba', 'Bag pipe', 'Fiddle', 'Shanai', 'Tinkle Bell', 'Agogo', 'Steel Drums', 'Woodblock', 'Taiko Drum', 'Melodic Tom', 'Synth Drum', 'Reverse Cymbal', 'Guitar Fret Noise', 'Breath Noise', 'Seashore', 'Bird Tweet', 'Telephone Ring', 'Helicopter', 'Applause', 'Gunshot']

_GM_NAME_HINTS = [(("bass ", "basso ", "contrabb "), 33), (("chitarr ", "guitar "), 25), (("piano ", "pianof "), 0), (("organ ", "organo "), 19), (("string ", "archi ", "violin ", "cello "), 48), (("pad ",), 89), (("lead ",), 80), (("vox ", "voce ", "vocal ", "choir ", "coro "), 52), (("flaut ", "flute "), 73), (("sax ",), 65), (("trump ", "tromba "), 56), (("tromb ",), 57), (("synth ",), 81)]

def _guess_program(name):
    low = (name or "").lower()
    for keys, prog in _GM_NAME_HINTS:
        if any(k in low for k in keys): return prog
    return 0

DRUM_GROUPS = [('drum_kick', {GM_KICK}), ('drum_snare', {GM_SNARE}), ('drum_hat', {GM_HAT_CLOSED, GM_HAT_OPEN, GM_RIDE, 44}),
               ('drum_clap', {GM_CLAP}), ('drum_perc', {GM_RIMSHOT, GM_TOM_HIGH, 54, 56, 70, 75, 43, 45, 47, 48}), ('drum_fx', {49, 57, 119})]
DRUM_TRACK_NAMES = {'drums': 'Drums', 'drum_kick': 'Kick', 'drum_snare': 'Snare', 'drum_hat': 'Hat', 'drum_clap': 'Clap', 'drum_perc': 'Perc', 'drum_fx': 'Crash / FX'}

def split_drum_track(tracks):
    events = tracks.get('drums')
    if not events: return tracks
    out = {k: v for k, v in tracks.items() if k != 'drums'}
    known = set()
    for key, pitches in DRUM_GROUPS:
        known |= pitches
        ev = [e for e in events if e['pitch'] in pitches]
        if ev: out[key] = ev
    rest = [e for e in events if e['pitch'] not in known]
    if rest: out['drums'] = rest
    return out

def _arrange_faithful(mid, all_notes, g, secmap, tracks, headers, root, scale):
    """FAITHFUL: le tracce melodiche originali vengono ri-arrangiate nella struttura DJ
    (niente note in intro/outro, solo batteria) con swing del genere; la batteria è del nuovo genere."""
    q, bt, grid = TICKS_BEAT // 4, 4 * TICKS_BEAT, TICKS_BEAT // 16
    free_channels = [c for c in range(16) if c != DRUM_CH]
    by_track = {}
    for nt in all_notes: by_track.setdefault(nt['track'], []).append(nt)
    prepared = {}
    for ti, lst in by_track.items():
        prepared[ti] = [(int(round(nt['tick'] / grid)) * grid, max(grid, int(round(nt['dur'] / grid)) * grid),
                         snap_to_scale(nt['pitch'], root, scale), nt['vel']) for nt in lst]
    first_bar = min(st for arr in prepared.values() for st, _d, _p, _v in arr) // bt
    end = max(st + du for arr in prepared.values() for st, du, _p, _v in arr)
    loop_bars = max(1, -(-(end - first_bar * bt) // bt))
    buckets = {ti: {} for ti in prepared}
    for ti, arr in prepared.items():
        for st, du, p, v in arr:
            buckets[ti].setdefault(st // bt - first_bar, []).append((st % bt, du, p, v))

    avg = {ti: sum(p for _s, _d, p, _v in arr) / len(arr) for ti, arr in prepared.items()}
    bass_t = {ti for ti, a in avg.items() if a < 52}
    lead_t = ({max(avg, key=avg.get)} - bass_t) if len(avg) >= 3 else set()
    all_t = set(prepared)

    def active(mel, idx, length):
        non_bass = all_t - bass_t
        if mel == 'drop': res = all_t
        elif mel == 'build': res = non_bass | (bass_t if idx >= length // 2 else set())
        elif mel == 'break2': res = non_bass
        else: res = (non_bass - lead_t) or non_bass
        return res or all_t

    keys = {}
    for track_idx, ti in enumerate(sorted(prepared)):
        mt = mid.tracks[ti]
        name = next((m.name for m in mt if m.type == 'track_name'), None)
        track_key = (name or '').strip() or f'instrument_{track_idx}'
        base_key, k = track_key, 2
        while track_key in tracks or track_key in DRUM_TRACK_NAMES:
            track_key = f'{base_key} {k}'; k += 1
        tracks[track_key] = []
        hd = _extract_instrument_header(mt)
        if hd: headers[track_key] = hd
        keys[ti] = (track_key, free_channels[track_idx % len(free_channels)])

    swing = g['swing']
    for bar, B in enumerate(secmap):
        idx, length = B['idx'], B['length']
        if not (B['layers'] & (MELODIC | EVENT)): continue
        mel = B['sec'] if B['sec'] in ('break1', 'break2', 'build', 'drop') else 'break1'   # eventi: suonano le battute originali
        base = bar * bt
        sec_end = base + (length - idx) * bt
        ob = idx % loop_bars
        vf = {'break1': 0.8, 'break2': 0.8, 'build': 0.75 + 0.25 * idx / max(1, length - 1), 'drop': 1.0}[mel]
        for ti in active(mel, idx, length):
            key, ch = keys[ti]
            for rel, du, pitch, vel in buckets[ti].get(ob, ()):
                st = base + rel
                if swing and abs(rel % (2 * q) - q) <= grid // 2: st += int(swing * q)
                du = min(du, sec_end - st)
                if du > 0: _note(tracks[key], st, du, pitch, vel * vf, ch)

def _tame_scale(scale):
    """Se il DNA ha troppe note (MIDI cromatico) usa una scala a 7 note vicina a quella rilevata."""
    if len(scale) <= 8: return scale
    ideal = [0, 2, 3, 5, 7, 8, 10] if _is_minor_scale(scale) else [0, 2, 4, 5, 7, 9, 11]
    sel = [i for i in ideal if i in scale]
    return sel if len(sel) >= 5 else ideal

def _add_reese(g, tracks):
    """Reese bass: la linea di basso raddoppiata su un altro canale; build_automation la scorda con il pitch bend."""
    if g.get('bass_style') == 'reese' and tracks.get('bassline'):
        tracks['reese'] = [dict(e, channel=7) for e in tracks['bassline']]


# ================= SCALA "RANDOM" SCELTA IN BASE AL GENERE =================
# Probabilita' di una scala minore. Dal Lakh clean (tonalita' dei brani unici): Techno 82%, Hip-hop 70%, Eurodance 68%, Dance/Electronic 58%,
# Synth-pop 53%, Reggae 50%, Disco 46%, Funk 40%, R&B 34%, Soul 30%. Gli altri generi non hanno dati: valori stimati (non misurati).
_P_MINOR = {'techno': .70, 'minimal_techno': .82, 'underground': .82, 'industrial': .85, 'acid': .8, 'hip_hop': .70, 'trap': .85, 'trance': .68,
            'psytrance': .85, 'edm_2000s': .58, 'elettronico': .58, 'synthpop': .53, 'reggae': .50, 'disco': .46, 'space_disco': .5, 'funk': .40,
            'r&b': .34, 'soul': .15, 'jazz': .45, 'house_90s': .54, 'commerciale_90s': .5, 'ambient': .5, 'drone': .6}
_MINOR_SCALES = (('Minore naturale', 60), ('Dorico', 20), ('Pentatonica minore', 10), ('Minore armonica', 5), ('Frigio', 5))
_MAJOR_SCALES = (('Maggiore', 75), ('Misolidio', 25))

def random_scale_for_genre(genre, rng):
    """Scala 'Random' pesata sul genere: prima maggiore o minore (da _P_MINOR, 0.65 se il genere non ha dati), poi una scala di quella famiglia."""
    pool = _MINOR_SCALES if rng.random() < _P_MINOR.get(genre, 0.65) else _MAJOR_SCALES
    return rng.choices([n for n, _ in pool], weights=[w for _, w in pool])[0]

# ================= GIRI DI ACCORDI PER GENERE (gradi 0-based della scala: 0=I/i, 3=IV/iv, 4=V/v, 5=VI/vi, 6=VII) =================
_L_STATIC = [[0, 0, 0, 0], [0, 0, 0, 6], [0, 0, 3, 0], [0, 0, 5, 6]]
_L_MINOR = {
    'techno': _L_STATIC, 'minimal_techno': _L_STATIC, 'minimal': _L_STATIC, 'underground': _L_STATIC, 'industrial': _L_STATIC,
    'acid': [[0, 0, 0, 0], [0, 0, 6, 0], [0, 0, 3, 6]], 'dub_techno': [[0, 3, 0, 3], [0, 0, 0, 0], [0, 6, 0, 6]],
    'house_90s': [[0, 6, 5, 6], [0, 5, 2, 6], [0, 3, 6, 2]], 'deep': [[0, 6, 0, 2], [1, 0, 2, 3], [3, 5, 0, 0], [0, 2, 0, 2], [6, 5, 4, 0], [0, 1, 0, 3], [0, 3, 5, 4], [2, 0, 6, 0]],
    'soulful_house': [[0, 3, 6, 2], [3, 6, 2, 5], [0, 5, 3, 6]], 'afro_house': [[0, 6, 5, 6], [0, 3, 0, 6], [0, 5, 6, 0]],
    'amapiano': [[0, 3, 5, 6], [0, 5, 3, 6], [0, 6, 5, 3]], 'uk_garage': [[0, 5, 3, 6], [5, 3, 0, 6], [0, 3, 6, 5]],
    'trance': [[0, 5, 2, 6], [0, 6, 5, 4], [5, 2, 6, 0]], 'psytrance': [[0, 0, 5, 6], [0, 0, 0, 6], [0, 6, 0, 5]],
    'edm_2000s': [[0, 5, 2, 6], [0, 6, 5, 4], [5, 2, 6, 0]], 'elettronico': [[0, 5, 2, 6], [0, 6, 5, 6], [0, 3, 5, 6]],
    'hardstyle': [[0, 5, 2, 6], [0, 6, 5, 6], [0, 0, 5, 6]], 'commerciale_90s': [[0, 5, 2, 6], [0, 3, 5, 6], [0, 6, 5, 4]],
    'synthpop': [[0, 5, 2, 6], [0, 3, 5, 6], [0, 6, 5, 4]], 'synthwave': [[0, 5, 2, 6], [0, 6, 5, 4], [0, 3, 6, 5]],
    'chiptune': [[0, 5, 2, 6], [0, 6, 5, 6], [0, 3, 6, 0]], 'vaporwave': [[3, 6, 2, 5], [0, 5, 3, 6], [5, 3, 6, 0]],
    'hyperpop': [[0, 5, 2, 6], [0, 6, 5, 4], [5, 6, 0, 0]], 'future_bass': [[5, 3, 0, 6], [0, 5, 3, 6], [3, 5, 0, 6]],
    'trap': [[0, 5, 6, 4], [0, 5, 3, 6], [0, 6, 5, 4], [0, 0, 5, 6]], 'hip_hop': [[0, 5, 3, 6], [0, 3, 5, 6], [5, 3, 0, 6], [0, 6, 5, 6]],
    'reggaeton': [[0, 6, 5, 6], [0, 5, 6, 0], [0, 3, 6, 5]], 'trip_hop': [[0, 5, 3, 6], [0, 3, 0, 6], [5, 3, 0, 0]],
    'r&b': [[3, 6, 2, 5], [0, 5, 3, 6], [5, 3, 0, 6]], 'soul': [[3, 6, 2, 5], [0, 5, 3, 6], [0, 3, 6, 2]], 'jazz': [[1, 4, 0, 0], [0, 3, 6, 2], [5, 1, 4, 0], [3, 6, 2, 5]],
    'funk': [[0, 0, 3, 3], [0, 3, 0, 6], [0, 0, 3, 6]], 'disco': [[3, 6, 2, 5], [0, 3, 6, 2], [5, 3, 0, 6], [0, 0, 0, 0], [0, 4, 0, 4], [6, 0, 0, 0], [6, 0, 4, 0], [0, 3, 0, 3], [5, 4, 5, 4], [3, 0, 0, 4]],
    'space_disco': [[0, 3, 6, 5], [3, 6, 2, 5], [0, 5, 3, 6]], 'reggae': [[0, 3, 0, 3], [0, 6, 0, 6], [0, 3, 0, 6], [0, 2, 0, 6], [0, 3, 5, 4], [0, 6, 5, 4], [0, 3, 0, 4]],
    'drum_n_bass': [[0, 5, 2, 6], [0, 6, 5, 6], [0, 3, 5, 6]], 'jungle': [[0, 0, 3, 0], [0, 0, 5, 6], [0, 0, 0, 0]],
    'dubstep': [[0, 0, 0, 5], [0, 0, 6, 5], [0, 0, 5, 6]], 'breakcore': [[0, 0, 0, 0], [0, 0, 6, 0], [0, 0, 5, 6]],
    'glitch': [[0, 3, 2, 6], [0, 5, 3, 6], [0, 0, 5, 6]], 'idm': [[0, 3, 2, 6], [0, 2, 5, 6], [0, 5, 3, 0]],
    'ambient': [[0, 5, 3, 6], [0, 2, 5, 6], [0, 0, 5, 5]], 'drone': [[0, 0, 0, 0], [0, 0, 0, 5], [0, 0, 3, 3]],
    'lowercase': [[0, 0, 0, 0], [0, 0, 3, 0]], 'microsound': [[0, 0, 0, 0], [0, 0, 5, 0]], 'onkyo': [[0, 0, 0, 0], [0, 0, 0, 3]],
    'noise': [[0, 0, 0, 0], [0, 0, 6, 0]], 'harsh_noise': [[0, 0, 0, 0]], 'musique_concrete': [[0, 0, 0, 0], [0, 0, 5, 0], [0, 3, 0, 6]],
    'sperimentale': [[0, 3, 2, 6], [0, 0, 5, 0], [0, 5, 3, 0]], 'minimalismo_ritmico': [[0, 0, 2, 0], [0, 0, 3, 0], [0, 0, 0, 5]],
    'armonico': [[3, 6, 2, 5], [0, 5, 3, 6], [0, 3, 6, 2]]}
_L_MAJOR = [[0, 4, 5, 3], [0, 5, 3, 4], [0, 3, 4, 3], [0, 5, 1, 4], [0, 3, 0, 4], [0, 3, 1, 4], [3, 4, 0, 5]]   # + I-IV-ii-V e IV-V-I-vi (giri pop, Fonzi)
_L_MAJOR_GENRE = {'jazz': [[1, 4, 0, 5], [0, 5, 1, 4], [2, 5, 1, 4], [1, 4, 0, 3]],      # ii-V-I e giri di turnaround
                  'soul': [[0, 3, 0, 3], [0, 4, 0, 4], [3, 4, 0, 0], [0, 0, 5, 5], [4, 3, 4, 3], [5, 1, 0, 1], [0, 2, 3, 0], [0, 0, 0, 0]],      # giri dei MIDI soul (I-IV, I-V, IV-V-I-I, I-I-vi-vi, V-IV-V-IV, vi-ii-I-ii, I-iii-IV-I, vamp)
                  'disco': [[5, 0, 5, 0], [5, 4, 3, 4], [2, 1, 2, 4], [0, 0, 0, 0], [4, 0, 4, 0], [5, 6, 0, 0], [5, 4, 3, 3]],      # vi-I, vi-V-IV-V (Bee Gees), III-ii-III-V (Get Down), vamp sulla tonica
                  'reggae': [[0, 3, 0, 3], [0, 4, 3, 4], [0, 1, 4, 0], [0, 1, 3, 0], [3, 3, 4, 5], [0, 3, 4, 3], [0, 5, 3, 4], [0, 4, 5, 3]]}   # giri dei MIDI reggae analizzati (I-IV, I-V-IV-V, I-ii-V-I, I-ii-IV-I, IV-IV-V-vi)
_L_MAJOR_CLOSE = [[0, 3, 4, 0], [0, 1, 4, 0], [3, 1, 4, 0]]      # giri che chiudono con la cadenza V-I (De Cia: l'armonizzazione conclude con V -> I)   # I-V-vi-IV, I-vi-IV-V, ...

# Voice leading (DeSantis "Voice Leading and Inversions"; RedBow pp. 13-14): di ogni accordo si sceglie l'inversione (ottava di ogni nota) che sposta meno le voci rispetto all'accordo
# precedente, tenendo ferme le note comuni; l'accordo resta in una finestra di registro e di ampiezza limitata. Nessuna scelta casuale: il resto della generazione non cambia.
VL_DRIFT = 1.5        # peso dello scostamento del centro dell'accordo dal registro d'origine (semitoni di movimento per semitono di deriva)
VL_SPAN_MAX = 14       # ampiezza massima dell'accordo in semitoni
VL_WIN = (-4, 17)      # finestra di registro rispetto a lo: [lo-4, lo+17)

def _vl_voice(prev, pcs, lo):
    """Altezze dell'accordo (classi di altezza pcs) con minimo spostamento da prev (lista di altezze ordinate, o None). Senza prev: impilato in [lo, lo+12) come prima."""
    base = [_pc_pitch(pc, lo) for pc in pcs]
    if not prev or len(prev) != len(pcs): return base
    opts = [[p for p in range(lo + VL_WIN[0], lo + VL_WIN[1]) if p % 12 == pc % 12] for pc in pcs]
    best = None
    for combo in itertools.product(*opts):
        srt = sorted(combo)
        if len(set(srt)) < len(srt) or srt[-1] - srt[0] > VL_SPAN_MAX: continue
        key = (sum(abs(a - b) for a, b in zip(srt, prev)) + VL_DRIFT * abs(sum(srt) / len(srt) - (lo + 6)), srt[-1] - srt[0])      # penalita' di deriva: l'accordo resta vicino al registro d'origine
        if best is None or key < best[0]: best = (key, list(combo))
    return best[1] if best else base

# Techno: le quattro progressioni piu' usate della guida (minore naturale o dorica) come periodi di 8 battute con un accordo ogni 2 battute: A = prime 4 battute, B = le successive
_TECHNO_PAIRS = [([0, 0, 5, 5], [0, 0, 5, 5]),      # i-VI
                 ([0, 0, 6, 6], [5, 5, 6, 6]),      # i-VII-VI(-VII)
                 ([0, 0, 3, 3], [6, 6, 0, 0]),      # i-iv-VII(-i)
                 ([0, 0, 5, 5], [2, 2, 6, 6])]      # i-VI-III-VII

def _pick_loops(g, scale):
    """Due giri (A e B) tipici del genere; se la scala ha la terza maggiore si usano giri da modo maggiore."""
    if g.get('fixed_loops'):                                  # brano simile: giri presi dal profilo del MIDI
        return list(g['fixed_loops'][0]), list(g['fixed_loops'][1])
    major = 4 in scale[:3]
    if g.get('_name') == 'techno' and not major and random.random() < g.get('melodic_loops', 0):
        a, b = random.choice(_TECHNO_PAIRS); return list(a), list(b)
    pool = _L_MAJOR_GENRE.get(g.get('_name'), _L_MAJOR) if major else _L_MINOR.get(g.get('_name'))
    if not pool or random.random() < 0.15: return None      # il 15% resta casuale per varieta'
    if major and g.get('_name') not in _L_MAJOR_GENRE:       # periodo di 8 battute: A chiude sulla dominante (semicadenza, 'proposta'), B risolve con V-I (cadenza, 'risposta')
        a = list(random.choice([x for x in pool if x[-1] == 4]))
        b = list(random.choice(_L_MAJOR_CLOSE if random.random() < 0.65 else [x for x in pool if x != a]))
        return a, b
    a = list(random.choice(pool)); b = list(random.choice([x for x in pool if x != a] or pool))
    return a, b

def _arrange_generative(g, root, scale, secmap, tracks, bm=None):
    """GENERATIVE: ignora le note originali, usa solo tonalità/scala (DNA). 7 ruoli + batteria,
    ognuno attivo solo nelle sezioni dove ha senso."""
    q = TICKS_BEAT // 4
    bm = bm or plan_meter(g, len(secmap), False)
    scale = _tame_scale(scale)
    n = len(scale)
    pc_of = lambda d: (root + scale[d % n]) % 12
    for role in ('sub_bass', 'bassline', 'pad', 'chords', 'arp', 'lead', 'fx_perc'): tracks[role] = []
    def _rand_prog():
        head = 0 if random.random() < 0.85 else random.choice([3, 4])
        return [head] + random.choices([2, 3, 4, 5, 1, 6], weights=[2, 3, 4, 3, 1, 1], k=3)
    prog_a, prog_b = _pick_loops(g, scale) or (_rand_prog(), _rand_prog())
    use7 = random.random() < g.get('seventh', 0.35)       # accordi di settima (Deep, Soul, R&B... quasi sempre)
    use9 = random.random() < g.get('ninth', 0.0)          # con la nona
    ped = bool(g.get('bass_pedal')) and random.random() < g['bass_pedal']      # basso a pedale: resta sulla tonica (con quinta, terza e settima) mentre gli accordi sopra si muovono
    bass_style = g.get('bass_style')
    chord_off = g['chord_off'] if 'chord_off' in g else random.choice([0, 1, 2, 2, 3])   # dove cadono gli stab degli accordi nel gruppo (reggae: sempre sul levare)
    arp_base, lead_oct = random.choice([60, 67, 72]), random.choice([67, 72])
    bass_root_p, lead_p = BASS_ROOT_P.get(bass_style, random.uniform(0.6, 0.9)), random.uniform(0.3, 0.6)
    if ped: bass_root_p = min(bass_root_p, 0.85)
    bass_steps = [s for s in range(16) if g['bass'][s]]
    bass_gap = _gaps(bass_steps) if bass_steps else {}
    lead_base = [random.randrange(n) if random.random() < lead_p else None for _ in range(16)]
    lead = lead_base
    lead_q, lead_a = _question(lead_base, n), _answer(lead_base)
    trip_n, trip_mot = 6, None
    arp_mode, R = 'up', random.randint
    mel_st = {'cur': None, 'tpl': _mel_template()}
    vl_prev = {}

    for bar, B in enumerate(secmap):
        layers, idx, length, prev = B['layers'], B['idx'], B['length'], B['prev']
        if not (layers & (MELODIC | EVENT)): continue
        m = bm[bar]; base, L, pi, gstarts = m['start'], m['L'], m['idx'], m['gstarts']
        gst, bt = set(gstarts), L * q
        if bar % 4 == 0:
            arp_mode = random.choice(['up', 'updown', 'rand'])
            blk = lead_base
            if bar > 0:
                op = random.choice(['transpose', 'invert', 'drop'])
                if op == 'transpose': lead_base = [(x + 1) % n if x is not None else None for x in lead_base]; blk = lead_base
                elif op == 'invert': lead_base = list(reversed(lead_base)); blk = lead_base
                else: blk = _thin(lead_base, 0.3)
            lead_q, lead_a = _question(blk, n), _answer(blk)      # frase di 4 battute: domanda, domanda, domanda variata, risposta
            mel_st['tpl'] = list(mel_st['real']) if (MOTIF_PHRASE_REUSE and (bar // 4) % 2 == 1 and mel_st.get('real')) else _mel_template()      # frase pari: nuovo contorno; frase dispari: torna il motivo della precedente (A A')
            mel_st['phrase_start'] = True
        lead = lead_a if bar % 4 == 3 else (_thin(lead_q) if bar % 4 == 2 else lead_q)
        d = (prog_a if (bar // 4) % 2 == 0 else prog_b)[bar % 4]
        d_next = (prog_a if ((bar + 1) // 4) % 2 == 0 else prog_b)[(bar + 1) % 4]
        d_prev = (prog_a if ((bar - 1) // 4) % 2 == 0 else prog_b)[(bar - 1) % 4] if bar > 0 else d
        cpcs = [pc_of(d), pc_of(d + 2), pc_of(d + 4)] + ([pc_of(d + 6)] if use7 else []) + ([pc_of(d + 8)] if use9 else [])
        rpc = cpcs[0]
        ramp = idx / max(1, length - 1)
        roll_any, energy = bool(layers & {'roll', 'rolls'}), 'clap' in layers
        if 'event' in layers:       # un suono isolato e piano in un punto a caso della battuta
            _note(tracks['lead'], base + random.randrange(L) * q, 2 * q, _pc_pitch(pc_of(random.randrange(n)), lead_oct), 32 + R(0, 18), 5)

        # SUB BASS + BASSLINE: il basso e' portante (bass = pattern del genere, bassl = solo sui battiti e piu' piano)
        if 'bass' in layers or 'bassl' in layers:
            soft, fb = 'bass' not in layers, _fade(B, 'bass')
            bcp = [pc_of(0), pc_of(4), pc_of(4), pc_of(2), pc_of(6)] if ped else cpcs        # pedale: tonica, quinta (piu' frequente), terza, settima
            brp = bcp[0]
            _note(tracks['sub_bass'], base, bt - 20, _pc_pitch(brp, 24), int((84 if soft else 100) * fb), 0)
            hit = 0
            last_hit = max([s_ for s_ in range(L) if g['bass'][pi[s_]] and not (soft and s_ not in gst)] or [-1])
            for s in range(L):
                if not g['bass'][pi[s]]: continue
                if soft and s not in gst: continue
                pc = _bass_pc(bass_style, hit, bcp, brp, bass_root_p)
                if s == last_hit and not ped and d_next != d and g.get('bass_approach') and random.random() < g['bass_approach']:      # nota d'approccio sull'ultimo colpo prima del cambio di accordo: la quinta o mezzo tono sotto la nuova radice
                    pc = pc_of(d + 4) if random.random() < 0.5 else (pc_of(d_next) - 1) % 12
                gap = bass_gap[pi[s]] if L == 16 else min(bass_gap[pi[s]], L - s)
                oc, dur, vx = _bass_shape(bass_style, hit, gap, L - s, s); hit += 1
                _note(tracks['bassline'], base + s * q, dur * q - 15, _pc_pitch(pc, 36) + oc, min(127, max(1, int(((82 if soft else 95) + (5 if s in gst else 0) + vx) * fb))), 1)

        # PAD: accordo lungo
        if 'pad' in layers:
            pad_vel = int(((62 if energy else 52) + (int(15 * ramp) if roll_any else 0)) * _fade(B, 'pad'))
            if g.get('open_pad') or g.get('open_voicing'):       # voicing aperto: fondamentale e quinta in basso, terza/settima/nona sopra (pack Deep House: nota piu bassa 53, piu alta 69)
                _pps = [_pc_pitch(cpcs[0], 48), _pc_pitch(cpcs[2], 48)] + [_pc_pitch(pc, 60) for pc in [cpcs[1]] + cpcs[3:]]
            else:
                _pps = _vl_voice(vl_prev.get('pad'), cpcs, g.get('pad_lo', 48)); vl_prev['pad'] = sorted(_pps)
            for _pp in _pps: _note(tracks['pad'], base, bt - 10, _pp, pad_vel, 2)

        # CHORDS: stab (chords) o accordi lunghi (chordsl)
        c_steps, c_dur, c_vel = [], 0, 0
        if 'chords' in layers: c_steps, c_dur, c_vel = [x + chord_off for x in gstarts if x + chord_off < L and (not g.get('skank24') or x in (4, 12))], q + q // 2, (65 + int(25 * ramp)) if roll_any else 80
        elif 'chordsl' in layers: c_steps, c_dur, c_vel = [gstarts[0], gstarts[len(gstarts) // 2]], 2 * TICKS_BEAT - 20, 58
        cf = _fade(B, 'chords')
        _cv_vl = None
        if c_steps and not g.get('open_voicing'): _cv_vl = _vl_voice(vl_prev.get('chords'), cpcs, g.get('chords_lo', 55)); vl_prev['chords'] = sorted(_cv_vl)
        if g.get('skank_double') and 'chords' in layers: c_steps = sorted(set(c_steps + [x + 1 for x in c_steps if x + 1 < L]))
        for s in c_steps:
            if 'chords' in layers and not roll_any and random.random() > 0.85: continue
            _dbl = bool(g.get('skank_double')) and s % 4 == 3
            _sw8 = int(g.get('swing8', 0) * 4 * q) if s % 4 in (2, 3) else 0
            _cvs = ([_pc_pitch(cpcs[0], 43), _pc_pitch(cpcs[2], 55)] + [_pc_pitch(pc, 60) for pc in [cpcs[1]] + cpcs[3:]]) if g.get('open_voicing') else (_cv_vl or [_pc_pitch(pc, g.get('chords_lo', 55)) for pc in cpcs])      # aperto: fondamentale giu', terza/settima su
            for _pv in _cvs: _note(tracks['chords'], base + s * q + _sw8, c_dur // 2 if _dbl else c_dur, _pv, int((c_vel + R(0, 8)) * cf * (0.75 if _dbl else 1.0)), 3)

        # ARP sulle note dell'accordo (arp = densita' del genere, arpl = meta')
        if 'arp' in layers or 'arpl' in layers:
            tones = sorted(_pc_pitch(pc, arp_base) + 12 * k for pc in cpcs for k in (0, 1))
            factor = (1.0 if 'arp' in layers else 0.5) * ((0.85 + 0.15 * ramp) if roll_any else 1.0)
            a_vel = 72 if energy else ((58 + int(20 * ramp)) if roll_any else 52)
            af, NT = _fade(B, 'arp'), len(tones)
            for s in range(L):
                if random.random() < min(1.0, g['arp_density'] * factor):
                    if arp_mode == 'up': i = s % NT
                    elif arp_mode == 'updown':
                        k = s % (2 * (NT - 1)); i = k if k < NT else 2 * (NT - 1) - k
                    else: i = random.randrange(NT)
                    sw = int(g['swing'] * q) if s % 2 == 1 else 0
                    sub_ = bool(g.get('arp_sub'))       # chiptune: arpeggi rapidi a 1/32
                    _note(tracks['arp'], base + s * q + sw, (q // 2 - 5) if sub_ else (q - 10), tones[i], int((a_vel + R(0, 8)) * af), 4)
                    if sub_: _note(tracks['arp'], base + s * q + sw + q // 2, q // 2 - 5, tones[(i + 1) % NT], int((a_vel - 8 + R(0, 8)) * af), 4)

        # LEAD: motivo pieno (lead) o versione rada sui battiti (leadl)
        trip = bool(g.get('lead_triplet')) and ('lead' in layers or 'leadl' in layers)
        if trip:        # Hardstyle: melodia in terzine, griglia 1/8T (12 posizioni per battuta)
            if idx == 0: trip_n = 12 if (energy and random.random() < 0.5) else 6
            full_t, lf_t, step_t = 'lead' in layers, _fade(B, 'lead'), (L * q) // 12
            pos_t = [j for j in range(12) if not (trip_n == 6 and j % 2) and (full_t or j % 3 == 0)]
            mel_t = _melody_bar(pos_t, {j for j in pos_t if j % 3 == 0}, {d % n, (d + 2) % n, (d + 4) % n}, d, n, mel_st, 0 if bar % 4 < 2 else (1 if bar % 4 == 2 else 2))
            for j in pos_t:
                _note(tracks['lead'], base + j * step_t, step_t - 10, _deg_pitch(root, scale, mel_t[j], lead_oct), int((88 if full_t else 70) * lf_t), 5)
        l_steps = [] if trip else [s for s, v in enumerate(lead) if v is not None]
        if ('lead' in layers or 'leadl' in layers) and l_steps:
            full, lf, gaps = 'lead' in layers, _fade(B, 'lead'), _gaps(l_steps)
            ct_deg = {d % n, (d + 2) % n, (d + 4) % n} | ({(d + 6) % n} if use7 else set())
            mel = _melody_bar([s_ for s_ in range(L) if lead[pi[s_]] is not None and (full or s_ in gst)], gst | {x for x in range(0, L, 4)}, ct_deg, d, n, mel_st, 0 if bar % 4 < 2 else (1 if bar % 4 == 2 else 2))
            mel_st['chg_in'], mel_st['chg_next'] = d != d_prev, d_next != d
            cb = _corpus_bar(g, bar, n, ct_deg, mel_st) if L == 16 else None
            for s, dg, du_ in (cb or ()):
                if not full and s not in gst: continue
                _note(tracks['lead'], base + s * q + (int(g.get('swing8', 0) * 4 * q) if s % 4 == 2 else 0), (du_ if full else 8) * q - 10, _deg_pitch(root, scale, dg, lead_oct), int((88 if full else 70) * lf), 5)
            for s in (range(L) if cb is None else ()):
                lp = pi[s]
                if lead[lp] is None: continue
                if not full and s not in gst: continue
                gp = gaps[lp] if L == 16 else min(gaps[lp], L - s)
                du = gp * q - 10 if full else 2 * TICKS_BEAT - 10
                dg = mel.get(s)
                if dg is None: continue
                _note(tracks['lead'], base + s * q + (int(g.get('swing8', 0) * 4 * q) if s % 4 == 2 else 0), du, _deg_pitch(root, scale, dg, lead_oct), int((88 if full else 70) * lf), 5)

        # FX: impatto quando entra qualcosa di nuovo + riser nelle ultime 2 battute di una sezione con rullata
        if idx == 0 and (layers - prev):
            _note(tracks['fx_perc'], base, bt - 10, _pc_pitch(rpc, 72), 110 if ('clap' in layers and 'clap' not in prev) else 75, 6)
        riser = min(2, length)
        if roll_any and idx >= length - riser:
            k0 = (idx - (length - riser)) * 8
            for k, s in enumerate([int(x * L / 8) for x in range(8)]):
                j = k0 + k
                _note(tracks['fx_perc'], base + s * q, q * 2 - 10,
                      _pc_pitch(root, 60) + scale[j % n] + 12 * (j // n), 60 + int(50 * (j + 1) / (riser * 8)), 6)

def generate_multitrack(mid_file_bytes, g, submode, bars, seed, split_drums=True):
    random.seed(seed)
    g = vary_genre(g, seed, g.get('_name'))
    bars, sections = compute_structure(bars, g.get('timeline'), seed)
    secmap = section_map(sections, bars)
    bm = plan_meter(g, bars, submode != 'faithful', seed)
    mid = mido.MidiFile(file=mid_file_bytes)
    all_notes = notes_from_midi(mid)
    if not all_notes:
        raise ValueError("Il file MIDI non contiene note melodiche (i canali batteria vengono ignorati).")
    root, scale = extract_dna(all_notes)
    tracks, headers = {}, {}
    if submode == 'faithful':
        _arrange_faithful(mid, all_notes, g, secmap, tracks, headers, root, scale)
    else:
        _arrange_generative(g, root, scale, secmap, tracks, bm)
        _add_reese(g, tracks)
    drums = build_drum_events(g, secmap, bm)
    if drums: tracks['drums'] = drums
    if submode != 'faithful': _bass_kick_composite(g, tracks, 'bassline')      # il basso fedele resta quello del MIDI caricato
    tracks = {k: v for k, v in tracks.items() if v}
    tracks = _finalize_tracks(tracks, g, seed, split_drums)
    return tracks, root, scale, headers, bars

def generate_from_scratch(g, dna, bars, seed, split_drums=True):
    """Multitraccia generativa senza MIDI originale: tonalità e scala scelte (o random)."""
    random.seed(seed)
    root, scale = dna
    g = vary_genre(g, seed, g.get('_name'))
    bars, sections = compute_structure(bars, g.get('timeline'), seed)
    secmap = section_map(sections, bars)
    tracks, headers = {}, {}
    bm = plan_meter(g, bars, True, seed)
    _arrange_generative(g, root, scale, secmap, tracks, bm)
    _add_reese(g, tracks)
    drums = build_drum_events(g, secmap, bm)
    if drums: tracks['drums'] = drums
    _bass_kick_composite(g, tracks, 'bassline')
    tracks = {k: v for k, v in tracks.items() if v}
    tracks = _finalize_tracks(tracks, g, seed, split_drums)
    for _k, _v in (g.get('pan') or {}).items():              # posizione stereo (CC10): kick e basso al centro, lead a sinistra, texture a destra (guida Techno)
        if _k in tracks: headers[_k] = [{'type': 'control_change', 'control': 10, 'value': _v}]
    return tracks, root, scale, headers, bars

def _events_to_notes(events):
    notes = [[s, en, max(0, min(127, int(p))), max(1, min(127, int(v)))] for s, en, p, v, _ch in _pair_events(events)]
    by_pitch = {}
    for nt in notes: by_pitch.setdefault(nt[2], []).append(nt)
    cleaned_all = []
    for lst in by_pitch.values():
        lst.sort(key=lambda x: (x[0], -x[3]))
        cleaned = []
        for nt in lst:
            if cleaned and nt[0] - cleaned[-1][0] < 24: cleaned[-1][1] = max(cleaned[-1][1], nt[1]); continue   # stesso attacco (anche con humanize): una nota sola
            if cleaned and cleaned[-1][1] > nt[0]: cleaned[-1][1] = nt[0]
            cleaned.append(nt)
        cleaned_all.extend(cleaned)
    cleaned_all.sort(key=lambda x: (x[0], x[2]))
    return cleaned_all


# ================= GUIDA LOGIC PRO X: PRESET E CATENE DI SEGNALE PER GENERE =================
GUIDE_TEXT = """
ACID
1. Sub Bass: ES2 (Sine Sub) -> Channel EQ (HPF 30Hz) -> Compressor (Sidechain)
2. Bassline: Retro Synth (Tube Acid Bass) -> Channel EQ -> Compressor -> Overdrive -> AutoFilter (Resonance alta)
3. Chords: Alchemy (Dub Chords) -> Channel EQ -> Step FX (Gating)
4. Pad: Alchemy (Dark Pad) -> Channel EQ -> Chorus -> Send: ChromaVerb
5. Arp: Retro Synth (Sync Arp) -> Channel EQ -> Stereo Delay (Ping-Pong)
6. Lead: Retro Synth (Saw Lead) -> Channel EQ -> Phat FX (Presence) -> Stereo Delay -> Send: ChromaVerb
7. FX Perc: Alchemy (White Noise Riser) -> Channel EQ -> AutoFilter
8. Drums: Drum Machine Designer (TR-909) -> Channel EQ -> Compressor -> Phat FX (sul Kick)

AFRO_HOUSE
1. Sub Bass: Alchemy (Warm Sub) -> Channel EQ -> Compressor
2. Bassline: Studio Bass (Session) -> Channel EQ -> Compressor (Vintage FET)
3. Chords: Alchemy (Marimba) -> Channel EQ -> Chorus
4. Pad: Alchemy (Warm Pad) -> Channel EQ -> Send: Space Designer
5. Arp: Alchemy (Kalimba) -> Channel EQ -> Stereo Delay
6. Lead: Alchemy (Steel Drums o Flute) -> Channel EQ -> Send: ChromaVerb
7. FX Perc: Alchemy (Percussive FX) -> Channel EQ
8. Drums: Drum Machine Designer (Tuned Urban) -> Channel EQ -> Enveloper -> Compressor

AMAPIANO
1. Sub Bass: Alchemy (Sub Bass) -> Channel EQ -> Compressor
2. Bassline: Alchemy (Log Drum Bass) -> Channel EQ -> Compressor -> Phat FX (Saturation)
3. Chords: Alchemy (Soft Keys) -> Channel EQ -> Chorus
4. Pad: Alchemy (Warm Pad) -> Channel EQ -> Send: ChromaVerb
5. Arp: Alchemy (Log Drum) -> Channel EQ -> AutoFilter (Lento)
6. Lead: Alchemy (Flute) -> Channel EQ -> Stereo Delay
7. FX Perc: Alchemy (Perc FX) -> Channel EQ
8. Drums: Drum Machine Designer (Percussion Kit) -> Channel EQ -> Enveloper -> Compressor

DEEP
1. Sub Bass: Retro Synth (Deep Sub) -> Channel EQ -> Compressor
2. Bassline: Retro Synth (Deep Bass) -> Channel EQ -> Compressor (Sidechain)
3. Chords: Vintage Electric Piano (Rhodes) -> Channel EQ -> Chorus -> Vintage EQ
4. Pad: Alchemy (Warm Pad) -> Channel EQ -> Chorus -> Send: ChromaVerb
5. Arp: Alchemy (Lush Arp) -> Channel EQ -> Stereo Delay
6. Lead: Alchemy (Soft Lead) -> Channel EQ -> Send: Space Designer
7. FX Perc: Alchemy (White Noise) -> Channel EQ -> AutoFilter
8. Drums: Drum Machine Designer (LinnDrum) -> Channel EQ -> Compressor (Studio VCA)

DISCO
1. Sub Bass: Alchemy (Sub Bass) -> Channel EQ -> Compressor
2. Bassline: Studio Bass (Session o Slap) -> Channel EQ -> Compressor -> Phat FX
3. Chords: Vintage Clav (Wah Clav) -> Channel EQ -> AutoFilter (Wah) -> Compressor
4. Pad: Studio Strings (Disco Strings) -> Channel EQ -> Send: Space Designer (Hall)
5. Arp: Retro Synth (Arp) -> Channel EQ -> Stereo Delay
6. Lead: Studio Horns (R&B Section) -> Channel EQ -> Compressor -> Send: ChromaVerb
7. FX Perc: Alchemy (Perc FX) -> Channel EQ
8. Drums: Drum Kit Designer (SoCal) -> Channel EQ -> Compressor

DUB_TECHNO
1. Sub Bass: Alchemy (Clean Sub) -> Channel EQ -> Compressor
2. Bassline: Alchemy (Dub Sub Bass) -> Channel EQ -> Compressor -> Tape Delay
3. Chords: Alchemy (Dub Chords) -> Channel EQ -> Tape Delay (Feedback alto) -> Send: ChromaVerb (Dark)
4. Pad: Alchemy (Textures) -> Channel EQ -> Send: Space Designer (Coda lunghissima)
5. Arp: Alchemy (Delay Arp) -> Channel EQ -> Stereo Delay
6. Lead: Alchemy (Dub Lead) -> Channel EQ -> Tape Delay -> Send: ChromaVerb
7. FX Perc: Alchemy (Tape Delay FX) -> Channel EQ
8. Drums: Drum Machine Designer (LinnDrum) -> Channel EQ -> Compressor -> Send: Tape Delay (Snare)

HOUSE_90S
1. Sub Bass: Alchemy (Sub Bass) -> Channel EQ -> Compressor
2. Bassline: Retro Synth (Warm Bass) -> Channel EQ -> Compressor
3. Chords: Vintage B3 Organ (Leslie) -> Channel EQ -> Compressor (Opto)
4. Pad: Alchemy (Warm Pad) -> Channel EQ -> Chorus -> Send: Space Designer
5. Arp: Alchemy (Piano Arp) -> Channel EQ -> Stereo Delay
6. Lead: Vintage Electric Piano (Rhodes) -> Channel EQ -> Chorus -> Send: ChromaVerb
7. FX Perc: Alchemy (Noise Sweep) -> Channel EQ
8. Drums: Drum Machine Designer (TR-909) -> Channel EQ -> Compressor

MINIMAL
1. Sub Bass: Retro Synth (Analog Sub) -> Channel EQ -> Compressor
2. Bassline: Retro Synth (Deep Bass) -> Channel EQ -> Compressor
3. Chords: Alchemy (Blips) -> Channel EQ -> Step FX
4. Pad: Alchemy (Minimal Pad) -> Channel EQ -> Send: ChromaVerb
5. Arp: Alchemy (Bleep Sequence) -> Channel EQ -> Stereo Delay (Breve)
6. Lead: Alchemy (Minimal Lead) -> Channel EQ -> Send: Space Designer
7. FX Perc: Alchemy (Click) -> Channel EQ
8. Drums: Drum Machine Designer (Minimal Kit) -> Channel EQ -> Enveloper -> Compressor

MINIMAL_TECHNO
1. Sub Bass: Retro Synth (Analog Sub) -> Channel EQ -> Compressor
2. Bassline: Retro Synth (Synced Metal Bass) -> Channel EQ -> Compressor -> Phat FX (Drive)
3. Chords: Alchemy (Dub Chords) -> Channel EQ -> Step FX (Modulazione filtro)
4. Pad: Alchemy (Textures) -> Channel EQ -> Send: Space Designer
5. Arp: Alchemy (Sync Arp) -> Channel EQ -> Stereo Delay
6. Lead: Alchemy (Soft Lead) -> Channel EQ -> Send: ChromaVerb
7. FX Perc: Alchemy (Glitch FX) -> Channel EQ
8. Drums: Drum Machine Designer (LinnDrum) -> Channel EQ -> Compressor

PSYTRANCE
1. Sub Bass: Alchemy (Clean Sub) -> Channel EQ -> Compressor
2. Bassline: Retro Synth (Rolling Bass) -> Channel EQ -> Compressor -> Overdrive
3. Chords: Alchemy (Psy Stab) -> Channel EQ -> Step FX
4. Pad: Alchemy (Psy Pad) -> Channel EQ -> Send: Space Designer (Lungo)
5. Arp: Alchemy (Psy Arp) -> Channel EQ -> Stereo Delay (Ping-Pong) -> Send: ChromaVerb
6. Lead: Retro Synth (Saw Lead) -> Channel EQ -> Phat FX (Drive) -> Stereo Delay
7. FX Perc: Alchemy (Riser) -> Channel EQ -> AutoFilter
8. Drums: Drum Machine Designer (TR-909) -> Channel EQ -> Compressor

SOULFUL_HOUSE
1. Sub Bass: Alchemy (Warm Sub) -> Channel EQ -> Compressor
2. Bassline: Retro Synth (Warm Bass) -> Channel EQ -> Compressor (Sidechain)
3. Chords: Vintage Electric Piano (Funk Piano) -> Channel EQ -> Chorus -> Overdrive
4. Pad: Alchemy (Warm Pad) -> Channel EQ -> Chorus -> Send: Space Designer
5. Arp: Alchemy (Lush Arp) -> Channel EQ -> Stereo Delay
6. Lead: Vintage Electric Piano (Rhodes) -> Channel EQ -> Send: ChromaVerb
7. FX Perc: Alchemy (Noise Sweep) -> Channel EQ
8. Drums: Drum Machine Designer (TR-909) -> Channel EQ -> Compressor

SPACE_DISCO
1. Sub Bass: Alchemy (Sub Bass) -> Channel EQ -> Compressor
2. Bassline: Studio Bass (Fretless) -> Channel EQ -> Chorus -> Compressor
3. Chords: Retro Synth (Arp) -> Channel EQ -> Step FX
4. Pad: Studio Strings (Disco Strings) -> Channel EQ -> Send: Space Designer
5. Arp: Retro Synth (Sync Arp) -> Channel EQ -> Stereo Delay
6. Lead: Alchemy (Space Lead) -> Channel EQ -> Send: ChromaVerb
7. FX Perc: Alchemy (Riser) -> Channel EQ
8. Drums: Drum Machine Designer (LinnDrum) -> Channel EQ -> Compressor

TECHNO
1. Sub Bass: ES2 (Sine Sub) -> Channel EQ -> Compressor
2. Bassline: Retro Synth (Synced Metal Bass) -> Channel EQ -> Compressor -> Phat FX (Distortion)
3. Chords: Alchemy (Dub Chords) -> Channel EQ -> Step FX (Gating ritmico)
4. Pad: Alchemy (Dark Pad) -> Channel EQ -> Send: Space Designer
5. Arp: Retro Synth (Sync Arp) -> Channel EQ -> Stereo Delay
6. Lead: Retro Synth (Saw Lead) -> Channel EQ -> Phat FX (Drive) -> Stereo Delay
7. FX Perc: Alchemy (Impact) -> Channel EQ
8. Drums: Drum Machine Designer (TR-909) -> Channel EQ -> Enveloper -> Compressor

TRANCE
1. Sub Bass: Alchemy (Clean Sub) -> Channel EQ -> Compressor
2. Bassline: Retro Synth (Offbeat Bass) -> Channel EQ -> Compressor
3. Chords: Alchemy (Trance Gate Pad) -> Channel EQ -> Step FX
4. Pad: Alchemy (Lush Pad) -> Channel EQ -> Send: Space Designer
5. Arp: Alchemy (Trance Gate Arp) -> Channel EQ -> Stereo Delay -> Send: ChromaVerb
6. Lead: Retro Synth (Saw Lead) -> Channel EQ -> Phat FX (Drive) -> Stereo Delay
7. FX Perc: Alchemy (Riser) -> Channel EQ -> AutoFilter
8. Drums: Drum Machine Designer (TR-909) -> Channel EQ -> Compressor

ARMONICO
1. Sub Bass: Alchemy (Sub Bass) -> Channel EQ -> Compressor
2. Bassline: Studio Bass (Session) -> Channel EQ -> Compressor
3. Chords: Vintage Electric Piano (Stage Piano) -> Channel EQ -> Chorus
4. Pad: Studio Strings (Singer Songwriter) -> Channel EQ -> Send: Space Designer
5. Arp: Alchemy (Soft Arp) -> Channel EQ -> Stereo Delay
6. Lead: Studio Strings (Small Section) -> Channel EQ -> Send: ChromaVerb
7. FX Perc: Alchemy (Soft Riser) -> Channel EQ
8. Drums: Drum Kit Designer (Studio Kit) -> Channel EQ -> Compressor

FUNK
1. Sub Bass: Alchemy (Sub Bass) -> Channel EQ -> Compressor
2. Bassline: Studio Bass (Session - Slap) -> Channel EQ -> Compressor -> Phat FX
3. Chords: Vintage Clav (Wah Clav) -> Channel EQ -> AutoFilter (Wah) -> Compressor
4. Pad: Vintage B3 Organ (Leslie) -> Channel EQ -> Chorus
5. Arp: Vintage Electric Piano (Funk Piano) -> Channel EQ -> Chorus -> Send: ChromaVerb
6. Lead: Studio Horns (Memphis Blast) -> Channel EQ -> Compressor -> Send: Space Designer
7. FX Perc: Alchemy (Perc FX) -> Channel EQ
8. Drums: Drum Kit Designer (SoCal) -> Channel EQ -> Enveloper -> Compressor

HIP_HOP
1. Sub Bass: Alchemy (808 Sub Bass) -> Channel EQ -> Compressor -> Phat FX (Soft Saturation)
2. Bassline: Studio Bass (Session) -> Channel EQ -> Compressor
3. Chords: Vintage Electric Piano (Funk Piano) -> Channel EQ -> Chorus -> Vintage EQ
4. Pad: Alchemy (Lush Pad) -> Channel EQ -> Send: ChromaVerb
5. Arp: Alchemy (Pluck) -> Channel EQ -> Stereo Delay
6. Lead: ES2 (Flute Lead) -> Channel EQ -> Chorus -> Send: Space Designer
7. FX Perc: Alchemy (Vinyl Noise) -> Channel EQ -> Bitcrusher
8. Drums: Drum Machine Designer (Trap 808) -> Channel EQ -> Bitcrusher -> Compressor

R&B
1. Sub Bass: Alchemy (Clean Sub) -> Channel EQ -> Compressor
2. Bassline: Studio Bass (Session) -> Channel EQ -> Compressor
3. Chords: Vintage Electric Piano (Rhodes) -> Channel EQ -> Chorus
4. Pad: Alchemy (Warm Pad) -> Channel EQ -> Send: Space Designer
5. Arp: Alchemy (Soft Pluck) -> Channel EQ -> Stereo Delay
6. Lead: Alchemy (Soft Lead) -> Channel EQ -> Send: ChromaVerb
7. FX Perc: Alchemy (Sweep) -> Channel EQ
8. Drums: Drum Machine Designer (R&B Kit) -> Channel EQ -> Compressor

REGGAE
1. Sub Bass: Alchemy (Sub Bass) -> Channel EQ -> Compressor
2. Bassline: Studio Bass (Classic) -> Channel EQ -> Compressor (Opto)
3. Chords: Vintage B3 Organ (Leslie) -> Channel EQ -> Compressor
4. Pad: Alchemy (Warm Pad) -> Channel EQ -> Send: Space Designer
5. Arp: Alchemy (Pluck) -> Channel EQ -> Stereo Delay
6. Lead: Studio Horns (R&B Section) -> Channel EQ -> Tape Delay -> Send: ChromaVerb
7. FX Perc: Alchemy (Dub Delay FX) -> Channel EQ -> Tape Delay
8. Drums: Drum Kit Designer (Portland) -> Channel EQ -> Compressor

REGGAETON
1. Sub Bass: Alchemy (Dembow Sub) -> Channel EQ -> Compressor
2. Bassline: Alchemy (Sub Bass) -> Channel EQ -> Compressor
3. Chords: Alchemy (Pads) -> Channel EQ -> Step FX
4. Pad: Alchemy (Warm Pad) -> Channel EQ -> Send: ChromaVerb
5. Arp: Alchemy (Pluck) -> Channel EQ -> Stereo Delay
6. Lead: Alchemy (Bell Lead) -> Channel EQ -> Send: Space Designer
7. FX Perc: Alchemy (Perc FX) -> Channel EQ
8. Drums: Drum Machine Designer (Tuned Urban) -> Channel EQ -> Enveloper -> Compressor

JAZZ
1. Sub Bass: Sampler (Acoustic Bass) -> Channel EQ -> Compressor
2. Bassline: Sampler (Acoustic Bass) -> Channel EQ -> Compressor
3. Chords: Sampler (Steinway Grand Piano) -> Channel EQ -> Compressor
4. Pad: Sampler (String Ensemble) -> Channel EQ -> Send: Space Designer
5. Arp: Sampler (Steinway Grand Piano) -> Channel EQ
6. Lead: Vintage Electric Piano (Classic Electric Piano) -> Channel EQ -> Compressor -> Send: ChromaVerb
7. FX Perc: Alchemy (Perc FX) -> Channel EQ
8. Drums: Drum Kit Designer (Roots) -> Channel EQ -> Compressor (leggero)

SOUL
1. Sub Bass: Alchemy (Sub Bass) -> Channel EQ -> Compressor
2. Bassline: Studio Bass (Session) -> Channel EQ -> Compressor
3. Chords: Vintage Electric Piano (Rhodes) -> Channel EQ -> Chorus
4. Pad: Studio Strings (Small Section) -> Channel EQ -> Send: Space Designer
5. Arp: Vintage Electric Piano (Funk Piano) -> Channel EQ -> Chorus
6. Lead: Studio Horns (Memphis Blast) -> Channel EQ -> Compressor -> Send: ChromaVerb
7. FX Perc: Alchemy (Perc FX) -> Channel EQ
8. Drums: Drum Kit Designer (Motown Revisited) -> Channel EQ -> Compressor

TRAP
1. Sub Bass: Alchemy (808 Sub Bass) -> Channel EQ -> Compressor -> Phat FX (Distortion)
2. Bassline: Alchemy (808 Sub Bass) -> Channel EQ -> Compressor
3. Chords: Alchemy (Dark Pad) -> Channel EQ -> Step FX
4. Pad: Alchemy (Dark Pad) -> Channel EQ -> Send: ChromaVerb
5. Arp: Alchemy (Bell Lead) -> Channel EQ -> Stereo Delay
6. Lead: Alchemy (Pluck) -> Channel EQ -> Send: Space Designer
7. FX Perc: Alchemy (Riser) -> Channel EQ
8. Drums: Drum Machine Designer (808 Flex) -> Channel EQ -> Bitcrusher -> Compressor

TRIP_HOP
1. Sub Bass: Alchemy (Sub Bass) -> Channel EQ -> Compressor
2. Bassline: Alchemy (Reese Bass) -> Channel EQ -> Compressor
3. Chords: Vintage Electric Piano (Wurlitzer) -> Channel EQ -> Chorus -> Overdrive
4. Pad: Alchemy (Dusty Pad) -> Channel EQ -> Send: Space Designer
5. Arp: Alchemy (Pluck) -> Channel EQ -> Stereo Delay
6. Lead: ES2 (Flute Lead) -> Channel EQ -> Send: ChromaVerb
7. FX Perc: Alchemy (Vinyl Noise) -> Channel EQ -> Bitcrusher
8. Drums: Drum Machine Designer (Dusty) -> Channel EQ -> Bitcrusher -> Compressor

UNDERGROUND
1. Sub Bass: Alchemy (808 Sub Bass) -> Channel EQ -> Compressor
2. Bassline: Alchemy (Sub Bass) -> Channel EQ -> Compressor
3. Chords: Alchemy (Dark Pad) -> Channel EQ -> Step FX
4. Pad: Alchemy (Dark Pad) -> Channel EQ -> Send: Space Designer
5. Arp: Alchemy (Pluck) -> Channel EQ -> Stereo Delay
6. Lead: Alchemy (Dark Lead) -> Channel EQ -> Send: ChromaVerb
7. FX Perc: Alchemy (Impact) -> Channel EQ
8. Drums: Drum Machine Designer (Dark Hip-Hop) -> Channel EQ -> Compressor

VAPORWAVE
1. Sub Bass: Alchemy (Sub Bass) -> Channel EQ -> Compressor
2. Bassline: Alchemy (Sub Bass) -> Channel EQ -> Compressor
3. Chords: Vintage Electric Piano (Rhodes) -> Channel EQ -> Chorus -> Tape Delay
4. Pad: Alchemy (70s Space Pad) -> Channel EQ -> Send: Space Designer (Lungo)
5. Arp: Alchemy (Arp) -> Channel EQ -> Stereo Delay
6. Lead: Alchemy (Soft Lead) -> Channel EQ -> Send: ChromaVerb
7. FX Perc: Alchemy (VHS Noise) -> Channel EQ -> Bitcrusher
8. Drums: Drum Machine Designer (808 Flex Gated) -> Channel EQ -> Compressor

BREAKCORE
1. Sub Bass: Alchemy (Sub Bass) -> Channel EQ -> Compressor
2. Bassline: Alchemy (Reese Bass) -> Channel EQ -> Phat FX (Distortion) -> Compressor
3. Chords: Alchemy (Glitch Chords) -> Channel EQ -> Bitcrusher
4. Pad: Alchemy (Dark Pad) -> Channel EQ -> Send: Space Designer
5. Arp: Alchemy (Glitch Arp) -> Channel EQ -> Step FX
6. Lead: ES2 (Glitch Lead) -> Channel EQ -> Bitcrusher -> Stereo Delay
7. FX Perc: Alchemy (Glitch FX) -> Channel EQ
8. Drums: Drum Machine Designer (Breakbeat) -> Channel EQ -> Enveloper -> Compressor (Vintage FET)

DRUM_N_BASS
1. Sub Bass: Alchemy (Clean Sub) -> Channel EQ (HPF 30Hz) -> Compressor
2. Bassline: Alchemy (Reese Bass) -> Channel EQ -> Phat FX (Filtro Drive Alto) -> Compressor
3. Chords: Alchemy (Future Chords) -> Channel EQ -> Chorus -> Step FX
4. Pad: Alchemy (Dark Pad) -> Channel EQ -> Send: Space Designer
5. Arp: Alchemy (Pluck Sequence) -> Channel EQ -> Stereo Delay
6. Lead: ES2 (Sharp Lead) -> Channel EQ -> Phat FX -> Stereo Delay -> Send: ChromaVerb
7. FX Perc: Alchemy (Noise Riser) -> Channel EQ -> AutoFilter
8. Drums: Drum Machine Designer (Amen Break) -> Channel EQ -> Enveloper -> Compressor

DUBSTEP
1. Sub Bass: Alchemy (Clean Sub) -> Channel EQ -> Compressor
2. Bassline: Alchemy (Growl Bass) -> Channel EQ -> Step FX (LFO Cutoff) -> Phat FX -> Compressor
3. Chords: Alchemy (Dark Chords) -> Channel EQ -> Step FX (Gating)
4. Pad: Alchemy (Dark Pad) -> Channel EQ -> Send: ChromaVerb
5. Arp: Alchemy (Glitch Arp) -> Channel EQ -> Bitcrusher
6. Lead: Retro Synth (Sync Lead) -> Channel EQ -> Phat FX -> Stereo Delay
7. FX Perc: Alchemy (Impact) -> Channel EQ -> Space Designer
8. Drums: Drum Machine Designer (Dubstep Kit) -> Channel EQ -> Compressor

FUTURE_BASS
1. Sub Bass: Alchemy (Clean Sub) -> Channel EQ -> Compressor
2. Bassline: Alchemy (Growl Bass) -> Channel EQ -> Phat FX -> Compressor
3. Chords: Alchemy (Future Chords) -> Channel EQ -> Chorus -> Step FX
4. Pad: Alchemy (Bright Pad) -> Channel EQ -> Send: Space Designer
5. Arp: Alchemy (Pluck) -> Channel EQ -> Stereo Delay
6. Lead: Alchemy (Bright Lead) -> Channel EQ -> Send: ChromaVerb
7. FX Perc: Alchemy (Riser) -> Channel EQ
8. Drums: Drum Machine Designer (Trap/Future) -> Channel EQ -> Compressor

GLITCH
1. Sub Bass: Alchemy (Sub Bass) -> Channel EQ -> Compressor
2. Bassline: Alchemy (Sub Bass) -> Channel EQ -> Compressor
3. Chords: Alchemy (Glitch Chords) -> Channel EQ -> Bitcrusher
4. Pad: Alchemy (Textures) -> Channel EQ -> Send: Space Designer
5. Arp: ES2 (Glitch Sequences) -> Channel EQ -> Step FX -> Stereo Delay
6. Lead: ES2 (Glitch Lead) -> Channel EQ -> Bitcrusher -> Send: ChromaVerb
7. FX Perc: Alchemy (Glitch FX) -> Channel EQ -> AutoFilter
8. Drums: Drum Machine Designer (Glitch Kit) -> Channel EQ -> Bitcrusher -> Compressor

IDM
1. Sub Bass: Alchemy (Sub Bass) -> Channel EQ -> Compressor
2. Bassline: Alchemy (Sub Bass) -> Channel EQ -> Compressor
3. Chords: Alchemy (Textures) -> Channel EQ -> Ringshifter
4. Pad: Alchemy (Textures) -> Channel EQ -> Send: Space Designer (Lungo)
5. Arp: Alchemy (Glitch Arp) -> Channel EQ -> Bitcrusher
6. Lead: Alchemy (Glitch Lead) -> Channel EQ -> AutoFilter -> Send: ChromaVerb
7. FX Perc: Alchemy (Glitch FX) -> Channel EQ
8. Drums: Drum Machine Designer (Chopped Breaks) -> Channel EQ -> Enveloper -> Compressor

JUNGLE
1. Sub Bass: Alchemy (Clean Sub) -> Channel EQ -> Compressor
2. Bassline: Alchemy (Reese Bass) -> Channel EQ -> Compressor
3. Chords: Alchemy (Dub Chords) -> Channel EQ -> Step FX
4. Pad: Alchemy (Textures) -> Channel EQ -> Send: Space Designer
5. Arp: Alchemy (Arp) -> Channel EQ -> Stereo Delay
6. Lead: ES2 (Sharp Lead) -> Channel EQ -> Send: ChromaVerb
7. FX Perc: Alchemy (Riser) -> Channel EQ
8. Drums: Drum Machine Designer (Amen Break) -> Channel EQ -> Enveloper -> Compressor

UK_GARAGE
1. Sub Bass: Alchemy (Sub Bass) -> Channel EQ -> Compressor
2. Bassline: Alchemy (Reese Bass) -> Channel EQ -> Compressor
3. Chords: Alchemy (Future Chords) -> Channel EQ -> Chorus -> Step FX
4. Pad: Alchemy (Warm Pad) -> Channel EQ -> Send: Space Designer
5. Arp: Alchemy (Vocal Chops) -> Channel EQ -> Stereo Delay
6. Lead: Alchemy (Pluck) -> Channel EQ -> Send: ChromaVerb
7. FX Perc: Alchemy (Riser) -> Channel EQ
8. Drums: Drum Machine Designer (2-Step) -> Channel EQ -> Compressor

CHIPTUNE
1. Sub Bass: ES2 (Square Sub) -> Channel EQ -> Compressor
2. Bassline: Retro Synth (Square Bass) -> Channel EQ -> Compressor
3. Chords: ES2 (Chip Chords) -> Channel EQ -> Bitcrusher
4. Pad: ES2 (Chip Pad) -> Channel EQ -> Send: ChromaVerb
5. Arp: ES2 (Chip Arp) -> Channel EQ -> Step FX
6. Lead: ES2 (LD Lake Lead) -> Channel EQ -> Bitcrusher -> Stereo Delay
7. FX Perc: ES2 (Chip FX) -> Channel EQ
8. Drums: Drum Machine Designer (8-bit) -> Channel EQ -> Bitcrusher -> Compressor

COMMERCIALE_90S
1. Sub Bass: Alchemy (Sub Bass) -> Channel EQ -> Compressor
2. Bassline: Retro Synth (Saw Bass) -> Channel EQ -> Compressor
3. Chords: Alchemy (Pop Chords) -> Channel EQ -> Step FX
4. Pad: Alchemy (Bright Pad) -> Channel EQ -> Send: Space Designer
5. Arp: Retro Synth (Arp) -> Channel EQ -> Stereo Delay
6. Lead: Retro Synth (Saw Lead) -> Channel EQ -> Phat FX -> Stereo Delay
7. FX Perc: Alchemy (Riser) -> Channel EQ
8. Drums: Drum Machine Designer (TR-909) -> Channel EQ -> Compressor

EDM_2000S
1. Sub Bass: Alchemy (Sub Bass) -> Channel EQ -> Compressor
2. Bassline: Retro Synth (Offbeat Bass) -> Channel EQ -> Compressor
3. Chords: Alchemy (EDM Chords) -> Channel EQ -> Step FX
4. Pad: Alchemy (Bright Pad) -> Channel EQ -> Send: Space Designer
5. Arp: Retro Synth (Arp) -> Channel EQ -> Stereo Delay
6. Lead: Retro Synth (Saw Lead) -> Channel EQ -> Phat FX (Drive) -> Stereo Delay
7. FX Perc: Alchemy (Riser) -> Channel EQ
8. Drums: Drum Machine Designer (TR-909) -> Channel EQ -> Compressor

ELETTRONICO
1. Sub Bass: Alchemy (Sub Bass) -> Channel EQ -> Compressor
2. Bassline: Retro Synth (Synced Bass) -> Channel EQ -> Compressor
3. Chords: Alchemy (Dub Chords) -> Channel EQ -> Step FX
4. Pad: Alchemy (Warm Pad) -> Channel EQ -> Send: Space Designer
5. Arp: Retro Synth (Sync Arp) -> Channel EQ -> Stereo Delay
6. Lead: Retro Synth (Saw Lead) -> Channel EQ -> Phat FX -> Stereo Delay
7. FX Perc: Alchemy (Sweep) -> Channel EQ
8. Drums: Drum Machine Designer (LinnDrum) -> Channel EQ -> Compressor

HARDSTYLE
1. Sub Bass: Alchemy (Sub Bass) -> Channel EQ -> Compressor
2. Bassline: Retro Synth (Saw Bass) -> Channel EQ -> Phat FX (Distortion) -> Compressor
3. Chords: Alchemy (Hard Chords) -> Channel EQ -> Step FX
4. Pad: Alchemy (Dark Pad) -> Channel EQ -> Send: Space Designer
5. Arp: Alchemy (Hard Arp) -> Channel EQ -> Stereo Delay
6. Lead: Retro Synth (Saw Lead) -> Channel EQ -> Phat FX (Drive) -> Stereo Delay
7. FX Perc: Alchemy (Impact) -> Channel EQ
8. Drums: Drum Machine Designer (Distorted Kick) -> Phat FX -> Channel EQ -> Compressor

HYPERPOP
1. Sub Bass: Alchemy (Sub Bass) -> Channel EQ -> Compressor
2. Bassline: Alchemy (Growl Bass) -> Channel EQ -> Phat FX -> Compressor
3. Chords: Alchemy (Bright Chords) -> Channel EQ -> Step FX
4. Pad: Alchemy (Bright Pad) -> Channel EQ -> Send: Space Designer
5. Arp: ES2 (Glitch Arp) -> Channel EQ -> Stereo Delay
6. Lead: ES2 (Glitch Lead) -> Channel EQ -> Bitcrusher -> Stereo Delay
7. FX Perc: Alchemy (Glitch FX) -> Channel EQ
8. Drums: Drum Machine Designer (Hard Kick) -> Channel EQ -> Bitcrusher -> Compressor

INDUSTRIAL
1. Sub Bass: Alchemy (Sub Bass) -> Channel EQ -> Compressor
2. Bassline: Alchemy (Metallic Bass) -> Channel EQ -> Phat FX -> Compressor
3. Chords: Alchemy (Metallic Chords) -> Channel EQ -> Bitcrusher
4. Pad: Alchemy (Metallic Pad) -> Channel EQ -> Send: Space Designer
5. Arp: Alchemy (Metallic Arp) -> Channel EQ -> Ringshifter
6. Lead: Alchemy (Metallic Lead) -> Channel EQ -> Bitcrusher -> Send: ChromaVerb
7. FX Perc: Alchemy (Industrial FX) -> Channel EQ
8. Drums: Drum Machine Designer (Distorted) -> Channel EQ -> Bitcrusher -> Compressor

MINIMALISMO_RITMICO
1. Sub Bass: Alchemy (Sub Bass) -> Channel EQ -> Compressor
2. Bassline: Alchemy (Sub Bass) -> Channel EQ -> Compressor
3. Chords: Alchemy (Marimba) -> Channel EQ -> Chorus
4. Pad: Alchemy (Warm Pad) -> Channel EQ -> Send: Space Designer
5. Arp: Alchemy (Marimba) -> Channel EQ -> Stereo Delay (Breve)
6. Lead: Alchemy (Koto) -> Channel EQ -> Send: ChromaVerb
7. FX Perc: Alchemy (Perc FX) -> Channel EQ
8. Drums: Drum Machine Designer (Tuned Percussion) -> Channel EQ -> Compressor

SYNTHPOP
1. Sub Bass: Alchemy (Sub Bass) -> Channel EQ -> Compressor
2. Bassline: Retro Synth (Saw Bass) -> Channel EQ -> Compressor
3. Chords: Alchemy (Pop Chords) -> Channel EQ -> Step FX
4. Pad: Alchemy (Bright Pad) -> Channel EQ -> Send: Space Designer
5. Arp: Alchemy (Arp) -> Channel EQ -> Stereo Delay
6. Lead: Retro Synth (Saw Lead) -> Channel EQ -> Phat FX (Presence) -> Stereo Delay
7. FX Perc: Alchemy (Sweep) -> Channel EQ
8. Drums: Drum Machine Designer (808 Flex) -> Channel EQ -> Compressor

SYNTHWAVE
1. Sub Bass: Alchemy (Sub Bass) -> Channel EQ -> Compressor
2. Bassline: Retro Synth (Warm Bass) -> Channel EQ -> Compressor -> Overdrive
3. Chords: Alchemy (80s Chords) -> Channel EQ -> Step FX
4. Pad: Alchemy (70s Space Pad) -> Channel EQ -> Send: Space Designer
5. Arp: Retro Synth (Arp) -> Channel EQ -> Stereo Delay
6. Lead: Retro Synth (Saw Lead) -> Channel EQ -> Phat FX (Presence) -> Stereo Delay
7. FX Perc: Alchemy (Riser) -> Channel EQ
8. Drums: Drum Machine Designer (LinnDrum) -> Channel EQ -> Compressor

AMBIENT
1. Sub Bass: Alchemy (Sub Drone) -> Channel EQ -> Send: Space Designer (100% Wet)
2. Bassline: Alchemy (Sub Drone) -> Channel EQ -> Send: Space Designer
3. Chords: Alchemy (Evolving Chords) -> Channel EQ -> Chorus -> Send: Space Designer
4. Pad: Alchemy (Atmospheres) -> Channel EQ -> Chorus -> Tape Delay -> Send: Space Designer
5. Arp: Alchemy (Soft Arp) -> Channel EQ -> AutoFilter -> Send: ChromaVerb
6. Lead: Sculpture (Bowed String) -> Channel EQ -> Ringshifter -> Send: Space Designer
7. FX Perc: Alchemy (Granular FX) -> Channel EQ -> Send: Space Designer

DRONE
1. Sub Bass: Alchemy (Sub Drone) -> Channel EQ -> Send: Space Designer
2. Bassline: Alchemy (Sub Drone) -> Channel EQ -> Send: Space Designer
3. Chords: Alchemy (Long Chords) -> Channel EQ -> Send: Space Designer
4. Pad: Alchemy (Motion Drone Pad) -> Channel EQ -> AutoFilter (Lento) -> Send: Space Designer
5. Arp: Alchemy (Slow Arp) -> Channel EQ -> AutoFilter -> Send: ChromaVerb
6. Lead: Sculpture (Physical Modeling) -> Channel EQ -> Ringshifter -> Send: Space Designer
7. FX Perc: Alchemy (Textures) -> Channel EQ -> Send: Space Designer

HARSH_NOISE
1. Sub Bass: Alchemy (Noise Bass) -> Channel EQ -> Phat FX -> Compressor
2. Bassline: Alchemy (Noise Bass) -> Channel EQ -> Bitcrusher
3. Chords: Alchemy (Noise Chords) -> Channel EQ -> Ringshifter
4. Pad: Alchemy (Noise Textures) -> Channel EQ -> Phat FX -> Send: Space Designer
5. Arp: Alchemy (Noise Arp) -> Channel EQ -> Step FX
6. Lead: Sculpture (Noise Textures) -> Channel EQ -> Bitcrusher -> Send: Space Designer
7. FX Perc: Alchemy (Sound FX) -> Channel EQ -> AutoFilter
8. Drums: Drum Machine Designer (Noise Samples) -> Channel EQ -> Bitcrusher -> Compressor

LOWERCASE
1. Sub Bass: Alchemy (Sub) -> Channel EQ -> Send: Space Designer
2. Bassline: Alchemy (Sub) -> Channel EQ -> Send: Space Designer
3. Chords: Alchemy (Micro-sounds) -> Channel EQ -> AutoFilter
4. Pad: Alchemy (Textures) -> Channel EQ -> Send: Space Designer
5. Arp: Alchemy (Micro-sounds) -> Channel EQ -> Ringshifter
6. Lead: Alchemy (Micro-sounds) -> Channel EQ -> Send: ChromaVerb
7. FX Perc: Alchemy (Micro-sounds) -> Channel EQ

MICROSOUND
1. Sub Bass: Alchemy (Sub) -> Channel EQ -> Send: Space Designer
2. Bassline: Alchemy (Sub) -> Channel EQ -> Send: Space Designer
3. Chords: Alchemy (Granular Textures) -> Channel EQ -> Ringshifter
4. Pad: Alchemy (Granular Textures) -> Channel EQ -> Send: Space Designer
5. Arp: Alchemy (Granular Textures) -> Channel EQ -> AutoFilter
6. Lead: Sculpture (Physical Modeling) -> Channel EQ -> Bitcrusher -> Send: Space Designer
7. FX Perc: Alchemy (Granular FX) -> Channel EQ -> Send: Space Designer

MUSIQUE_CONCRETE
1. Sub Bass: Alchemy (Sub) -> Channel EQ -> Send: Space Designer
2. Bassline: Alchemy (Sub) -> Channel EQ -> Send: Space Designer
3. Chords: Sculpture (Physical Modeling) -> Channel EQ -> Ringshifter
4. Pad: Sculpture (Physical Modeling) -> Channel EQ -> Send: Space Designer
5. Arp: Sculpture (Physical Modeling) -> Channel EQ -> AutoFilter
6. Lead: Sculpture (Physical Modeling) -> Channel EQ -> Send: Space Designer
7. FX Perc: Alchemy (Granular FX) -> Channel EQ -> Tape Delay -> Send: Space Designer

NOISE
1. Sub Bass: Alchemy (Noise) -> Channel EQ -> Phat FX
2. Bassline: Alchemy (Noise) -> Channel EQ -> Bitcrusher
3. Chords: Alchemy (White Noise) -> Channel EQ -> Ringshifter
4. Pad: Alchemy (White Noise) -> Channel EQ -> Send: Space Designer
5. Arp: Alchemy (White Noise) -> Channel EQ -> AutoFilter
6. Lead: Alchemy (Sound FX) -> Channel EQ -> Bitcrusher -> Send: Space Designer
7. FX Perc: Alchemy (Sound FX) -> Channel EQ -> Send: Space Designer

ONKYO
1. Sub Bass: Alchemy (Sub) -> Channel EQ -> Send: Space Designer
2. Bassline: Alchemy (Sub) -> Channel EQ -> Send: Space Designer
3. Chords: Alchemy (Micro-sounds) -> Channel EQ -> AutoFilter
4. Pad: Alchemy (Micro-sounds) -> Channel EQ -> Send: Space Designer
5. Arp: Alchemy (Micro-sounds) -> Channel EQ -> Ringshifter
6. Lead: Sculpture (Physical Modeling) -> Channel EQ -> Send: Space Designer
7. FX Perc: Alchemy (Micro-sounds) -> Channel EQ

SPERIMENTALE
1. Sub Bass: Alchemy (Sub) -> Channel EQ -> Send: Space Designer
2. Bassline: Alchemy (Sub) -> Channel EQ -> Send: Space Designer
3. Chords: Sculpture (Physical Modeling) -> Channel EQ -> Ringshifter
4. Pad: Sculpture (Physical Modeling) -> Channel EQ -> Send: Space Designer
5. Arp: Sculpture (Physical Modeling) -> Channel EQ -> AutoFilter
6. Lead: Sculpture (Physical Modeling) -> Channel EQ -> Send: Space Designer
7. FX Perc: Alchemy (Textures) -> Channel EQ -> Send: Space Designer
8. Drums: Drum Machine Designer (Random Hits) -> Channel EQ -> Bitcrusher -> Compressor
"""

def _parse_guide(text):
    out, cur = {}, None
    for ln in text.splitlines():
        s = ln.strip()
        if not s: continue
        m = re.match(r'^\d+\. ([^:]+): (.+)$', s)
        if m and cur: out[cur].append((m.group(1).strip(), m.group(2).strip()))
        elif re.match(r'^[A-Za-z0-9_&]+$', s): cur = s.lower(); out[cur] = []
    return out

GUIDE = _parse_guide(GUIDE_TEXT)
GUIDE_FILE_MSG = ''
try:
    _gp = Path(__file__).with_name('guida_logic_pro.txt')   # facoltativo: una guida aggiornata accanto allo script sostituisce quella interna
    if _gp.exists():
        _g2 = _parse_guide(_gp.read_text(encoding='utf-8'))
        GUIDE.update({k: v for k, v in _g2.items() if v}); GUIDE_FILE_MSG = f"Guida Logic caricata da {_gp.name} ({len(_g2)} generi)"
except Exception as _e: GUIDE_FILE_MSG = f"guida_logic_pro.txt ignorata: {_e}"

GUIDE_ROLE = {'sub_bass': 'Sub Bass', 'bassline': 'Bassline', 'bass': 'Bassline', 'reese': 'Bassline', 'chords': 'Chords', 'pad': 'Pad',
              'arp': 'Arp', 'lead': 'Lead', 'fx_perc': 'FX Perc'}

def guide_entry(genre, track_key):
    """(ruolo, catena completa) della guida per una traccia MIDI generata, oppure None."""
    role = 'Drums' if track_key in DRUM_TRACK_NAMES else GUIDE_ROLE.get(track_key)
    for r, chain in GUIDE.get(genre, []):
        if r == role: return r, chain
    return None

def guide_preset_names(genre, tracks):
    """{chiave_traccia: strumento} (primo elemento della catena), per scriverlo nel nome della traccia."""
    out = {}
    for k in tracks:
        e = guide_entry(genre, k)
        if e: out[k] = e[1].split(' -> ')[0]
    return out

def guide_report_block(genre, tracks):
    rows = GUIDE.get(genre)
    if not rows: return []
    lines = ["CATENA DI SEGNALE E PRESET (LOGIC PRO X) - " + GENRE_LABELS.get(genre, genre), ""]
    lines += [f"   {i}. {r}: {c}" for i, (r, c) in enumerate(rows, 1)]
    mapped = [(k, guide_entry(genre, k)) for k in tracks]
    mapped = [(k, e) for k, e in mapped if e]
    if mapped:
        lines += ["", "   Tracce di questo MIDI -> riga della guida:"]
        def _lp(k):
            if k in DRUM_TRACK_NAMES:
                dp = PROG_OPTS.get('drum_override')
                dp = auto_drum_program(genre) if dp is None else dp
                return f"  [Logic carica: {DRUM_KIT_INFO.get(dp, 'kit standard (SoCal)')}]"
            pg = role_program(genre, k)
            return f"  [Logic carica: {LOGIC_PATCH.get(pg, 'program ' + str(pg))}" + (f" - {PATCH_PLUGIN[pg]}" if pg in PATCH_PLUGIN else '') + "]" if pg is not None else ''
        lines += [f"   - {DRUM_TRACK_NAMES.get(k, k.replace('_', ' ').title())} -> {e[0]}: {e[1].split(' -> ')[0]}{_lp(k)}" for k, e in mapped]
    return lines + [""]

# Kit batteria che Logic carica con il program sul canale 10 (verificato con i file di prova; gli altri program danno SoCal o Orchestral Kit)
DRUM_KITS = {0: 'SoCal', 8: 'Retro Rock', 16: 'Epic Electro', 25: 'Boutique 808', 32: 'Roots'}
DRUM_KIT_INFO = {0: 'SoCal - Drum Kit Designer', 8: 'Retro Rock - Drum Kit Designer', 16: 'Epic Electro - Ultrabeat',
                 24: 'Boutique 808 - Drum Machine Designer', 25: 'Boutique 808 - Drum Machine Designer', 32: 'Roots - Drum Kit Designer'}
# Kit per genere: acustici dove la guida chiede Drum Kit Designer o breakbeat acustici, Epic Electro (Ultrabeat) per i generi duri e sintetici,
# Boutique 808 (l'unico kit di Drum Machine Designer raggiungibile via MIDI) per tutti gli altri.
_KIT_BY_GENRE = {'disco': 0, 'funk': 0, 'armonico': 0, 'soul': 8, 'jazz': 32, 'jungle': 8, 'reggae': 32, 'trip_hop': 32, 'minimalismo_ritmico': 32,
                 'industrial': 16, 'hardstyle': 16, 'breakcore': 16, 'hyperpop': 16, 'dubstep': 16, 'harsh_noise': 16, 'sperimentale': 16,
                 'glitch': 16, 'idm': 16, 'chiptune': 16, 'drum_n_bass': 16,
                 'trap': 25, 'hip_hop': 25, 'future_bass': 25, 'synthpop': 25, 'vaporwave': 25, 'r&b': 25, 'reggaeton': 25, 'underground': 25}
def auto_drum_program(genre): return _KIT_BY_GENRE.get(genre, 24)


# ================= PROGRAM GM PER GENERE (patch di Logic Pro verificate con i file di prova) =================
# Logic assegna a ogni CANALE la patch del primo program: ogni ruolo ha il suo canale, quindi il program sceglie lo strumento.
LOGIC_PATCH = {0: 'Steinway Grand Piano', 1: 'Afro-Cuban Piano', 2: 'Yamaha Grand Piano', 3: 'Before Talkies', 4: 'Classic Electric Piano',
               5: '80s FM Piano', 6: 'Harpsichord', 7: 'Classic D6', 8: 'Celesta', 9: 'Glockenspiel', 10: 'Mystic Vibes', 11: 'Vibraphone',
               12: 'Marimba', 13: 'Xylophone', 14: 'Tubular Bells', 15: 'Celtic Hammered Dulcimer', 17: 'Bebop Organ', 18: 'Classic Rock Organ',
               19: 'Wedding Organ', 20: 'Noble Organ', 21: 'Tango Accordion', 22: 'Tango Accordion', 23: 'Tango Accordion',
               24: 'Classical Acoustic Guitar', 25: 'Steel String Acoustic', 26: 'Roots Rock', 27: 'Classic Clean', 28: 'Tweed Picked Synth',
               29: 'British Stack Synth Lead', 30: 'Hard Rock', 31: 'Acoustic Guitar Harmonics',
               16: 'Tonewheel Organ', 32: 'Upright Studio Bass', 33: 'Fingerstyle Bass', 34: 'Picked Bass',
               35: 'Fretless Bass', 36: 'Picked Bass', 37: 'Picked Bass', 38: 'Pulse Bass', 39: 'Taureg Moon Bass', 40: 'Violins 1',
               41: 'Violas', 42: 'Cellos', 43: 'Basses', 44: 'Romance Strings', 45: 'Session Strings', 46: 'Harp', 47: 'Timpani', 48: 'String Ensemble', 49: 'Romance Strings', 50: 'Vintage Synth Strings',
               51: 'Synth Pop Strings', 52: 'Classical Ensemble', 53: 'Church Choir', 54: 'Dream Voice', 55: 'Full Brass', 56: 'Trumpets',
               57: 'Trombones', 58: 'Tuba', 59: 'Full Brass', 60: 'French Horns', 61: 'Full Brass', 62: 'Bright Synth Brass',
               63: 'Classic Synth Brass', 64: 'Saxophone', 65: 'Saxophone', 66: 'Saxophone', 67: 'Saxophone', 68: 'Oboe', 69: 'English Horn',
               70: 'Bassoon Solo', 71: 'Clarinet Solo', 72: 'Piccolo', 73: 'Flute Solo', 74: 'Medieval Recorder', 75: 'Peruvian Panpipes', 76: 'Mountain Flute', 77: 'Japanese Shakuhachi Flute', 78: 'Celtic Tin Whistle', 79: 'Mountain Flute',
               80: 'Reverse Engineering', 81: 'The Final Lead', 82: 'Deep Organ', 83: 'Pop Brass', 84: '80s Starlight', 85: 'Dream Voice',
               86: 'Power Fifths', 87: 'Soft Square Lead', 88: 'Glistening Pad', 89: 'Classic Pad', 90: 'Epic Cloud Formation',
               91: 'Synthetic Choir', 92: 'Pulse Strings', 93: 'Ghost Voices', 94: 'Tidal Space', 95: 'Slow Drift', 96: 'Crystal Rain',
               97: 'Distant Air', 98: 'Glass Sky', 99: 'Pipe Ambience', 100: 'Cosmonaut Space Capsule', 101: 'Fog Machine',
               102: 'Backwards Metal', 103: 'Spiraling Down', 104: 'Indian Sitar', 117: 'Orchestral Kit'}
# (sub_bass, bassline, pad, chords, arp, lead, fx_perc)
GENRE_PROGRAMS = {
    'techno': (39, 38, 94, 86, 80, 81, 102), 'minimal_techno': (39, 38, 94, 86, 80, 87, 101), 'minimal': (39, 38, 95, 0, 80, 87, 99),
    'underground': (39, 38, 93, 86, 80, 81, 102), 'acid': (39, 38, 94, 86, 87, 81, 102), 'industrial': (39, 38, 93, 86, 86, 86, 102),
    'hardstyle': (39, 38, 89, 86, 84, 81, 102), 'dub_techno': (39, 33, 95, 16, 96, 87, 99), 'deep': (39, 35, 95, 0, 96, 87, 99),
    'house_90s': (39, 38, 88, 16, 80, 83, 102), 'soulful_house': (39, 33, 91, 0, 96, 87, 99), 'afro_house': (39, 36, 89, 0, 96, 87, 101),
    'amapiano': (39, 39, 91, 0, 96, 87, 99), 'uk_garage': (39, 38, 91, 0, 96, 87, 102), 'trance': (39, 38, 88, 92, 84, 81, 102),
    'psytrance': (39, 38, 94, 86, 80, 81, 102), 'edm_2000s': (39, 38, 89, 92, 84, 81, 102), 'elettronico': (39, 38, 89, 92, 80, 81, 102),
    'synthpop': (39, 38, 89, 84, 80, 87, 96), 'synthwave': (39, 38, 88, 92, 80, 84, 96), 'commerciale_90s': (39, 38, 89, 83, 80, 87, 102),
    'future_bass': (39, 38, 91, 92, 87, 81, 102), 'hyperpop': (39, 38, 91, 84, 96, 81, 102), 'vaporwave': (39, 35, 88, 0, 84, 87, 96),
    'chiptune': (39, 38, 89, 87, 80, 87, 96), 'hip_hop': (39, 38, 95, 0, 96, 87, 101), 'trap': (39, 38, 93, 0, 96, 87, 102),
    'r&b': (39, 35, 91, 0, 96, 87, 99), 'soul': (39, 33, 91, 0, 96, 83, 99), 'jazz': (32, 32, 48, 0, 0, 4, 99), 'funk': (39, 36, 92, 16, 80, 83, 102),
    'disco': (39, 33, 92, 0, 44, 83, 96), 'space_disco': (39, 38, 92, 44, 84, 81, 96), 'reggae': (39, 33, 99, 16, 87, 83, 99),
    'reggaeton': (39, 38, 93, 0, 96, 87, 102), 'trip_hop': (39, 32, 95, 0, 96, 87, 101), 'drum_n_bass': (39, 38, 94, 86, 80, 81, 102),
    'jungle': (39, 38, 93, 16, 80, 87, 101), 'dubstep': (39, 38, 93, 86, 80, 86, 102), 'breakcore': (39, 38, 93, 86, 80, 86, 102),
    'glitch': (39, 38, 94, 84, 96, 87, 102), 'idm': (39, 38, 94, 84, 96, 87, 96), 'ambient': (39, 35, 90, 44, 96, 85, 99),
    'drone': (39, 39, 93, 90, 94, 85, 101), 'lowercase': (39, 35, 97, 97, 96, 98, 99), 'microsound': (39, 35, 97, 97, 96, 98, 99),
    'onkyo': (39, 35, 97, 97, 96, 98, 101), 'noise': (39, 38, 93, 86, 102, 86, 102), 'harsh_noise': (39, 38, 93, 86, 102, 86, 102),
    'musique_concrete': (39, 35, 97, 97, 96, 98, 101), 'sperimentale': (39, 35, 94, 90, 96, 98, 101),
    'minimalismo_ritmico': (39, 35, 95, 0, 96, 87, 99), 'armonico': (39, 33, 91, 0, 96, 85, 99)}
_PROG_ROLES = ('sub_bass', 'bassline', 'pad', 'chords', 'arp', 'lead', 'fx_perc')
_PROG_OLD = {'bass': 38, 'arp': 80, 'sub_bass': 39, 'bassline': 38, 'pad': 89, 'chords': 0, 'lead': 81, 'fx_perc': 117, 'reese': 39}
PROG_OPTS = _ThreadOpts({'genre': True, 'match': True})

# Plug-in strumento che Logic apre per ogni patch (letto dal Mixer di Logic con i file di prova). Non elencati = non verificati.
PATCH_PLUGIN = {**{n: 'Sampler' for n in (0, 1, 2, 3, 6, 8, 9, 11, 12, 13, 14, 15, 21, 22, 23, 24, 25, 26, 27, 30, 31, 32, 33, 34, 35, 36, 37, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 52, 53, 55, 56, 57, 58, 59, 60, 61, 64, 65, 66, 67, 68, 69, 70, 71, 72, 73, 74)},
                4: 'Vintage Electric Piano', 5: 'ES2', 50: 'ES2', 51: 'Retro Synth', 54: 'Alchemy', 62: 'ES2', 63: 'Retro Synth', 7: 'Vintage Clav', 10: 'Sculpture', 16: 'Vintage B3 Organ', 17: 'Vintage B3 Organ',
                18: 'Vintage B3 Organ', 28: 'Sculpture', 29: 'Sculpture', 38: 'ES2', 39: 'Alchemy', 75: 'Sampler', 76: 'Sculpture', 77: 'Sampler', 78: 'Sampler', 79: 'Sculpture',
                80: 'Retro Synth', 81: 'ES2', 83: 'Sampler', 84: 'Retro Synth', 85: 'Alchemy', 86: 'ES2', 87: 'ES2', 88: 'ES2', 89: 'ES2',
                90: 'Alchemy', 91: 'Retro Synth', 92: 'ES2', 93: 'Alchemy', 94: 'Alchemy', 95: 'ES2', 96: 'ES2', 97: 'Sculpture',
                98: 'Sculpture', 99: 'Sculpture', 100: 'Sculpture', 101: 'Retro Synth', 102: 'Alchemy', 103: 'ES2', 104: 'Sampler'}
# Patch verificate per (ruolo, plug-in richiesto dalla guida); si usa quella gia' scelta per il genere se ha gia' il plug-in giusto
_PLUGIN_POOLS = {
    'sub_bass': {'Alchemy': [39], 'ES2': [38]},
    'bassline': {'Alchemy': [39], 'ES2': [38], 'Studio Bass': [33, 35, 36, 32, 34]},
    'pad': {'Alchemy': [90, 94, 93, 85], 'ES2': [88, 89, 95, 92, 50], 'Sculpture': [97, 98, 99, 100], 'Retro Synth': [91, 51],
            'Vintage B3 Organ': [17], 'Studio Strings': [44, 48, 45, 52]},
    'chords': {'Alchemy': [94, 90, 93, 85], 'ES2': [92, 88, 89, 50], 'Sculpture': [97, 98, 99], 'Retro Synth': [91, 51], 'Vintage Electric Piano': [4],
               'Vintage Clav': [7], 'Vintage B3 Organ': [16, 17, 18], 'Studio Strings': [44, 48, 45, 52]},
    'arp': {'Alchemy': [93, 94, 102, 85], 'Retro Synth': [80, 84], 'ES2': [96, 87, 81], 'Sculpture': [99, 98, 97, 28], 'Vintage Electric Piano': [4]},
    'lead': {'Alchemy': [85, 102, 93], 'Retro Synth': [80, 84, 63], 'ES2': [81, 87, 86, 62], 'Sculpture': [98, 97, 76, 29], 'Vintage Electric Piano': [4],
             'Studio Strings': [44, 48], 'Studio Horns': [83, 55, 61, 60]},
    'fx_perc': {'Alchemy': [102, 94, 93], 'ES2': [96, 103], 'Retro Synth': [101], 'Sculpture': [99, 98, 97]}}
_ROLE_GUIDE = {'sub_bass': 'Sub Bass', 'bassline': 'Bassline', 'pad': 'Pad', 'chords': 'Chords', 'arp': 'Arp', 'lead': 'Lead', 'fx_perc': 'FX Perc'}

def _guide_plugin(genre, role):
    for r, chain in GUIDE.get(genre, []):
        if r == _ROLE_GUIDE.get(role):
            n = chain.split(' -> ')[0].split('(')[0].strip().lower()
            return {'es2': 'ES2', 'alchemy': 'Alchemy', 'retro synth': 'Retro Synth', 'sculpture': 'Sculpture', 'vintage electric piano': 'Vintage Electric Piano',
                    'vintage clav': 'Vintage Clav', 'vintage b3 organ': 'Vintage B3 Organ', 'studio strings': 'Studio Strings',
                    'studio horns': 'Studio Horns', 'studio bass': 'Studio Bass'}.get(n)
    return None

def role_program(genre, key):
    """Program GM per un ruolo: per-genere se attivo e se il genere e' in tabella, altrimenti la mappa fissa precedente."""
    row = GENRE_PROGRAMS.get(genre) if PROG_OPTS.get('genre') else None
    if row:
        role = {'bass': 'bassline', 'reese': 'sub_bass'}.get(key, key)
        if role in _PROG_ROLES:
            prog = row[_PROG_ROLES.index(role)]
            if PROG_OPTS.get('match'):
                want = _guide_plugin(genre, role)
                pool = _PLUGIN_POOLS.get(role, {}).get(want)
                if want and pool and prog not in pool and PATCH_PLUGIN.get(prog) != want:   # Studio Bass/Strings/Horns: va bene la patch campionata piu' vicina
                    prog = pool[sum(map(ord, genre)) % len(pool)]   # scelta stabile per genere, cosi' i generi non suonano tutti uguali
            return prog
    return _PROG_OLD.get(key)

# ================= MARKER DI SEZIONE + AUTOMAZIONI FILTRO (CC74) =================
import unicodedata

GENRE_LABELS = {
    'acid': 'Acid',
    'afro_house': 'Afro House',
    'amapiano': 'Amapiano',
    'ambient': 'Ambient',
    'armonico': 'Armonico',
    'breakcore': 'Breakcore',
    'chiptune': 'Chiptune',
    'commerciale_90s': "Commerciale anni '90",
    'deep': 'Deep House',
    'disco': 'Disco',
    'drone': 'Drone',
    'drum_n_bass': "Drum 'n' Bass",
    'dub_techno': 'Dub Techno',
    'dubstep': 'Dubstep',
    'edm_2000s': 'EDM anni 2000',
    'elettronico': 'Elettronico',
    'funk': 'Funk',
    'future_bass': 'Future Bass',
    'glitch': 'Glitch',
    'hardstyle': 'Hardstyle / Hardcore',
    'harsh_noise': 'Harsh Noise',
    'hip_hop': 'Hip Hop',
    'house_90s': "House anni '90",
    'hyperpop': 'Hyperpop / Deconstructed Club',
    'idm': 'IDM',
    'industrial': 'Industrial',
    'jungle': 'Jungle',
    'lowercase': 'Lowercase',
    'microsound': 'Microsound',
    'minimal': 'Minimal',
    'minimal_techno': 'Minimal Techno',
    'minimalismo_ritmico': 'Minimalismo Ritmico',
    'musique_concrete': 'Musique Concrète',
    'noise': 'Noise',
    'onkyo': 'Onkyo',
    'psytrance': 'Psytrance / Goa Trance',
    'r&b': 'R&B',
    'reggae': 'Reggae',
    'reggaeton': 'Reggaeton',
    'jazz': 'Jazz',
    'soul': 'Soul',
    'soulful_house': 'Soulful House',
    'space_disco': 'Space Disco',
    'sperimentale': 'Sperimentale',
    'synthpop': 'Synthpop',
    'synthwave': 'Synthwave',
    'techno': 'Techno',
    'trance': 'Trance',
    'trap': 'Trap',
    'trip_hop': 'Trip Hop / Downtempo',
    'uk_garage': 'UK Garage / 2-Step',
    'underground': 'Underground',
    'vaporwave': 'Vaporwave',
}

def _ascii(s):
    return unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode('ascii')

def section_markers(sections, bm):
    """[(tick, testo)] un marker per sezione: nome, battuta di inizio e strati che entrano (compaiono nella Marker List di Logic)."""
    out, prev = [], frozenset()
    for name, start, _length, layers in sections:
        ins, outs = sorted(layers - prev), sorted(prev - layers)
        txt = f"{name} - bar {start + 1}" + (" | +" + " +".join(ins) if ins else "") + (" | -" + " -".join(outs) if outs else "")
        out.append((bm[start]['start'], _ascii(txt)[:110]))
        prev = layers
    return out

_SYNTH_MIN = frozenset({'arp', 'arpl', 'lead', 'leadl', 'chords', 'chordsl', 'pad'})

def tempo_events(g, sections, bm):
    """[(tick, bpm)] se il genere ha un piano di tempo per sezione (Hyperpop: 70 -> 140 -> 94 -> ...), altrimenti None."""
    plan = g.get('tempo_plan')
    if not plan or len(plan) != len(sections): return None
    return [(bm[start]['start'], plan[i]) for i, (_n, start, _l, _ls) in enumerate(sections)]

def _tempo_line(tempo_ev):
    return "   Tempo variabile: " + " -> ".join(str(b) for _t, b in tempo_ev) + " BPM (un cambio di tempo per sezione, scritto nel MIDI)"

def build_automation(sections, bm, tracks, style=None, slow=False):
    """CC74 (cutoff/brightness) per le tracce melodiche: uno strato che entra apre il filtro in 4 battute (25 -> livello della sezione),
    i break lo chiudono un po', le sezioni con rullata (build) aprono il filtro fino a 127 nelle ultime 8 battute.
    Ritorna {chiave_traccia: [(tick, cc, valore)]}."""
    q = TICKS_BEAT // 4
    if 'bassline' in tracks:
        maps = {'sub_bass': ({'bass', 'bassl'}, {'bassl'}), 'bassline': ({'bass', 'bassl'}, {'bassl'}), 'pad': ({'pad'}, set()),
                'chords': ({'chords', 'chordsl'}, {'chordsl'}), 'arp': ({'arp', 'arpl'}, {'arpl'}), 'lead': ({'lead', 'leadl'}, {'leadl'})}
    else:
        maps = {'bass': ({'bass', 'bassl'}, {'bassl'}), 'arp': (set(_SYNTH_MIN), {'arpl', 'leadl', 'chordsl', 'pad'})}
    maps = {k: v for k, v in maps.items() if k in tracks}
    pts = {k: {} for k in maps}          # tick -> valore (l'ultimo scritto vince)
    last = {k: None for k in maps}
    def ramp(k, t0, t1, v0, v1, nsteps):
        for i in range(nsteps):
            pts[k][int(t0 + (t1 - t0) * i / nsteps)] = int(round(v0 + (v1 - v0) * i / nsteps))
        pts[k][max(int(t0), int(t1) - 1)] = int(v1)
    prev = frozenset()
    for name, start, length, layers in sections:
        t0 = bm[start]['start']
        tend = bm[start + length - 1]['start'] + bm[start + length - 1]['L'] * q
        avg = (tend - t0) / length
        roll_any = bool(layers & {'roll', 'rolls'})
        base = 110 if 'clap' in layers else 92
        W = min(8, length)
        ts = tend - W * avg
        for k, (tok, light) in maps.items():
            active = layers & tok
            if not active:
                last[k] = None; continue
            target = base if (active - light) else base - 28
            fresh = last[k] is None or not (prev & tok)
            R = min(4, length)
            if fresh:
                if roll_any and t0 + R * avg > ts: pass            # lo sweep del build copre gia' l'ingresso
                else: ramp(k, t0, t0 + R * avg, 25, target, R * 4)
            elif last[k] == 127: pts[k][t0] = target                  # dopo il build il filtro torna subito al livello normale
            elif abs(target - last[k]) > 4: ramp(k, t0, t0 + min(2, length) * avg, last[k], target, min(2, length) * 4)
            last[k] = target
            if slow and 'clap' in layers and (layers & {'arp', 'lead'}) and not roll_any and length >= 16 and (active - light):
                # guida Techno: "il movimento del filtro e' l'arrangiamento": il cutoff si apre lentamente su tutta la sezione (16-32 battute)
                v1 = min(127, target + 12)
                ramp(k, t0 + (R * avg if fresh else 0), tend - avg, target if fresh else max(40, target - 40), v1, max(4, length * 2)); last[k] = v1
            if roll_any:
                ramp(k, ts, tend, 25 if fresh else max(60, target - 40), 127, W * 4)
                last[k] = 127
        prev = layers
    out = {k: [(t, 74, v) for t, v in sorted(p.items())] for k, p in pts.items() if p}
    # glide (pitch bend) tra note vicine del basso: 808 lungo (trap) e slide dell'acid. Range del bend = 12 semitoni (RPN 0).
    if style in ('long', 'acid', 'logdrum', 'fretless'):
        max_gap, max_glen = {'long': (3840, 360), 'acid': (240, 100), 'logdrum': (480, 180), 'fretless': (480, 120)}[style]
        for k in ('sub_bass', 'bassline', 'bass'):
            if k not in tracks: continue
            ons = sorted([e for e in tracks[k] if e['type'] == 'on'], key=lambda e: e['tick'])
            glide = []
            for a_, b_ in zip(ons, ons[1:]):
                d = a_['pitch'] - b_['pitch']
                if d == 0 or abs(d) > 12 or b_['tick'] - a_['tick'] > max_gap or (b_['tick'] // 120 + b_['pitch']) % 5 >= 3: continue
                glen = min(b_['tick'] - a_['tick'], max_glen); n_ = max(2, glen // 60)
                for i in range(n_): glide.append((b_['tick'] + i * glen // n_, 'pb', int(max(-8192, min(8191, round(d / 12 * 8191 * (1 - i / n_)))))))
                glide.append((b_['tick'] + glen, 'pb', 0))
            if glide:
                rpn = [(0, 101, 0), (0, 100, 0), (0, 6, 12), (0, 38, 0), (0, 101, 127), (0, 100, 127)]
                out[k] = rpn + sorted(out.get(k, []) + glide, key=lambda x: x[0])
    # Acid (guida Acid: "il movimento del filtro e' il brano"): il cutoff e la risonanza (CC71) della 303 seguono la forma del brano: filtro chiuso nell'intro, apertura graduale nel groove,
    # break piu' chiuso, e nel rientro la 303 e' piu' aperta e aggressiva (cutoff e risonanza piu' alti); nell'outro il filtro si richiude.
    if style == 'acid' and 'bassline' in tracks:
        pk, seen_break, seen_second, outro_i = list(out.get('bassline', [])), False, False, 0
        PH = {'intro': (20, 55, 55, 65), 'groove': (55, 85, 65, 80), 'main': (85, 105, 80, 92), 'break': (95, 70, 92, 98), 'build': (None, None, 98, 118),
              'second': (100, 127, 105, 122), 'outro': (110, 25, 100, 55)}
        for name_, start_, length_, layers_ in sections:
            if not (layers_ & {'bass', 'bassl'}): continue
            t0_ = bm[start_]['start']; te_ = bm[start_ + length_ - 1]['start'] + bm[start_ + length_ - 1]['L'] * q
            if layers_ & {'roll', 'rolls'}: ph = 'build'
            elif 'kick' not in layers_: ph = 'break'; seen_break = True
            elif seen_second: ph = 'outro'
            elif seen_break and 'clap' in layers_: ph = 'second'; seen_second = True
            elif 'clap' in layers_: ph = 'main'
            elif layers_ & {'bass'}: ph = 'groove'
            else: ph = 'intro'
            c0, c1, r0, r1 = PH[ph]
            if ph == 'outro':                                    # la chiusura del filtro e' continua sulle sezioni dell'outro (110 -> 70 -> 25)
                c0, c1, r0, r1 = ((110, 70, 100, 78), (70, 25, 78, 55), (25, 25, 55, 55))[min(outro_i, 2)]; outro_i += 1
            n_ = max(4, length_ * 2)
            if c0 is not None:
                pk = [x for x in pk if not (x[1] == 74 and t0_ <= x[0] < te_)]
                pk += [(int(t0_ + (te_ - t0_) * i / n_), 74, int(round(c0 + (c1 - c0) * i / n_))) for i in range(n_)] + [(te_ - 1, 74, c1)]
            pk += [(int(t0_ + (te_ - t0_) * i / n_), 71, int(round(r0 + (r1 - r0) * i / n_))) for i in range(n_)] + [(te_ - 1, 71, r1)]
        out['bassline'] = sorted(pk, key=lambda x: x[0])
    # Wobble (dubstep): nei drop il cutoff del basso oscilla con un LFO sincronizzato (1/4, 1/8, 1/16 o 1/8T: cambia a ogni drop) e
    # ogni nota di basso parte con un tuffo di pitch bend (il "yoy", range 12 semitoni)
    if style == 'wobble':
        rates = (480, 240, 120, 160)
        for k in ('bassline', 'bass'):
            if k not in tracks: continue
            pk, drop_i = list(out.get(k, [])), 0
            ons_ = [e for e in tracks[k] if e['type'] == 'on']
            for name_, start_, length_, layers_ in sections:
                if 'bass' not in layers_ or 'clap' not in layers_: continue
                t0_ = bm[start_]['start']; te_ = bm[start_ + length_ - 1]['start'] + bm[start_ + length_ - 1]['L'] * q
                per = rates[drop_i % 4]; drop_i += 1
                pk = [x for x in pk if not (x[1] == 74 and t0_ <= x[0] < te_)]
                for t_ in range(t0_, te_, 30):
                    pk.append((t_, 74, int(70 + 50 * math.sin(2 * math.pi * (t_ - t0_) / per))))
                for e in ons_:
                    if t0_ <= e['tick'] < te_:
                        for i_ in range(6): pk.append((e['tick'] + i_ * 40, 'pb', int(4096 * (1 - i_ / 6))))
                        pk.append((e['tick'] + 240, 'pb', 0))
            out[k] = [(0, 101, 0), (0, 100, 0), (0, 6, 12), (0, 38, 0), (0, 101, 127), (0, 100, 127)] + sorted(pk, key=lambda x: x[0])
    # Reese: seconda traccia scordata (+0.17 semitoni) e cutoff che si muove lentamente (periodo 8 battute)
    if 'reese' in tracks:
        end = bm[-1]['start'] + bm[-1]['L'] * q
        out['reese'] = [(0, 'pb', 700)] + [(t, 74, int(75 + 35 * math.sin(2 * math.pi * t / (8 * 1920)))) for t in range(0, end, 960)]
    return out

def _show_html(html, height):
    """Mostra un blocco HTML: st.iframe se disponibile (components.html e' deprecato), altrimenti components.html."""
    if hasattr(st, 'iframe'): st.iframe(html, height=height)
    else: components.html(html, height=height)

def build_midi_file(tracks, bpm, mode, submode, headers=None, label=None, key_name=None, meter_plan=None, automation=None, markers=None, tempo_events=None, preset_names=None, drum_program=0, genre=None):
    headers = headers or {}
    faithful = (mode == 'multitrack' and submode == 'faithful')
    notes_by_track = {}
    for key, events in tracks.items():
        notes = _events_to_notes(events)
        if notes: notes_by_track[key] = (events[0].get('channel', 0), notes)

    mid = mido.MidiFile(type=1, ticks_per_beat=TICKS_BEAT)
    total_end = max((nt[1] for _, notes in notes_by_track.values() for nt in notes), default=0)
    t_tempo = mido.MidiTrack()
    t_tempo.append(mido.MetaMessage('set_tempo', tempo=mido.bpm2tempo(tempo_events[0][1] if tempo_events else bpm), time=0))
    ts_changes, prev_sig = [], None
    for m in (meter_plan or []):
        if m['sig'] != prev_sig: ts_changes.append((m['start'], m['sig'])); prev_sig = m['sig']
    if not ts_changes: ts_changes = [(0, (4, 4))]
    t_tempo.append(mido.MetaMessage('time_signature', numerator=ts_changes[0][1][0], denominator=ts_changes[0][1][1], time=0))
    if key_name:
        try: t_tempo.append(mido.MetaMessage('key_signature', key=key_name, time=0))
        except ValueError: pass
    if label:
        text = ("MIDI Forge - " + label).encode('ascii', 'ignore').decode('ascii')[:120]
        t_tempo.append(mido.MetaMessage('marker', text=text, time=0))
    timed = [(tk, 0, 'ts', sig) for tk, sig in ts_changes[1:]] + [(tk, 1, 'mk', txt) for tk, txt in (markers or [])] + [(tk, -1, 'tp', b_) for tk, b_ in (tempo_events or [])[1:]]
    timed.sort(key=lambda x: (x[0], x[1]))
    last = 0
    for tk, _o, kind, val in timed:
        if kind == 'ts': t_tempo.append(mido.MetaMessage('time_signature', numerator=val[0], denominator=val[1], time=tk - last))
        elif kind == 'tp': t_tempo.append(mido.MetaMessage('set_tempo', tempo=mido.bpm2tempo(val), time=tk - last))
        else: t_tempo.append(mido.MetaMessage('marker', text=val, time=tk - last))
        last = tk
    t_tempo.append(mido.MetaMessage('end_of_track', time=max(0, total_end - last)))
    mid.tracks.append(t_tempo)

    used_names = Counter()
    for key, (ch, notes) in notes_by_track.items():
        is_drums = (ch == DRUM_CH)
        header = list(headers.get(key, []))
        if not any(h['type'] == 'program_change' for h in header):
            if is_drums: pc = drum_program
            else:
                pc = None if faithful else role_program(genre, key)
                if pc is None: pc = _guess_program(key)
            header.append({'type': 'program_change', 'program': pc})
        bank = [h for h in header if h['type'] == 'control_change' and h['control'] in (0, 32)]
        pcs = [h for h in header if h['type'] == 'program_change'][:1]
        mix = {h['control']: h for h in header if h['type'] == 'control_change' and h['control'] not in (0, 32)}
        program = pcs[0]['program'] & 0x7F if pcs else None
        
        if is_drums: name = DRUM_TRACK_NAMES.get(key, 'Drums')
        elif key.startswith('instrument_'): name = GM_PROGRAM_NAMES[program] if program is not None else key
        elif faithful: name = key
        else: name = {'bass': 'Bass', 'arp': 'Synth', 'sub_bass': 'Sub Bass', 'bassline': 'Bass', 'pad': 'Pad', 'chords': 'Piano', 'lead': 'Lead', 'fx_perc': 'Percussion', 'drums': 'Drums', 'reese': 'Reese Bass'}.get(key, key.replace('_', ' ').title())
        
        if preset_names and key in preset_names: name = _ascii(f"{name} - {preset_names[key]}")[:60]
        used_names[name] += 1
        if used_names[name] > 1: name = f'{name} {used_names[name]}'
        
        midi_track = mido.MidiTrack()
        midi_track.append(mido.MetaMessage('track_name', name=name, time=0))
        for h in bank: midi_track.append(mido.Message('control_change', control=h['control'], value=h['value'], channel=ch, time=0))
        if program is not None: midi_track.append(mido.Message('program_change', program=program, channel=ch, time=0))
        for h in mix.values(): midi_track.append(mido.Message('control_change', control=h['control'], value=h['value'], channel=ch, time=0))
        
        ev = []
        for start, end, pitch, vel in notes:
            ev.append((end, 0, pitch, 0))
            ev.append((start, 1, pitch, vel))
        for tk, cc, val in (automation or {}).get(key, []):
            if cc == 'pb': ev.append((tk, -2, max(-8192, min(8191, int(val))), 0))   # pitch bend
            else: ev.append((tk, -1, cc, val))                 # CC prima delle note allo stesso tick
        ev.sort(key=lambda x: (x[0], x[1]))
        prev = 0
        for tick, kind, a_, b_ in ev:
            if kind == -2: midi_track.append(mido.Message('pitchwheel', pitch=a_, time=tick - prev, channel=ch))
            elif kind == -1: midi_track.append(mido.Message('control_change', control=a_, value=b_, time=tick - prev, channel=ch))
            else: midi_track.append(mido.Message('note_on' if kind else 'note_off', note=a_, velocity=b_, time=tick - prev, channel=ch))
            prev = tick
        midi_track.append(mido.MetaMessage('end_of_track', time=max(0, total_end - prev)))
        mid.tracks.append(midi_track)

    buf = io.BytesIO()
    mid.save(file=buf)
    buf.seek(0)
    return buf

def _style_line(g):
    return f"   Basso: {g.get('bass_style') or 'standard'} ({'libero sul kick' if g.get('bass_style') in BK_FREE_STYLES else 'tagliato prima di ogni kick'}) | accordi: settima {g.get('seventh', 0.35):.0%}, nona {g.get('ninth', 0.0):.0%} dei brani"

def _meter_line(meter_plan):
    if not meter_plan: return "   4/4 (tutto il brano)"
    c = Counter(m['key'] for m in meter_plan)
    if len(c) == 1: return f"   {next(iter(c))} (tutto il brano)"
    return "   Ciclo: " + " | ".join(f"{k} x{n}" for k, n in c.items()) + "  (cambi di time signature scritti nel MIDI)"

def generate_report(tracks, genre, mode, submode, bpm, bars, seed, root, scale, duration_mode, duration_seconds, original_filename, meter_plan=None, g_used=None, cc_markers=(False, False), tempo_ev=None):
    report = ["=" * 60, "MIDI FORGE UNIVERSALE - REPORT DI GENERAZIONE", "=" * 60, "", "DATA E ORA", f"   Generato il: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", "", "PARAMETRI GENERAZIONE", f"   File originale: {original_filename}", f"   Modalità: {mode.upper()}", f"   Sotto-modalità: {submode.upper()}", f"   Genere: {genre.upper()}", f"   Seed: {seed}", f"   BPM: {bpm}", f"   Battute: {bars}"]
    if duration_mode == "Minuti:Secondi" and duration_seconds:
        report.append(f"   Durata target: {duration_seconds // 60}:{duration_seconds % 60:02d}")
    total_q = sum(m['L'] for m in meter_plan) if meter_plan else bars * 16
    if tempo_ev:
        end_t = total_q * (TICKS_BEAT // 4)
        duration_actual = sum(((tempo_ev[i + 1][0] if i + 1 < len(tempo_ev) else end_t) - tk) / TICKS_BEAT * 60 / b_ for i, (tk, b_) in enumerate(tempo_ev))
    else:
        duration_actual = (total_q / 4 * 60) / bpm
    report.extend([f"   Durata effettiva: {int(duration_actual // 60)}:{int(duration_actual % 60):02d}", "", "METRO", _meter_line(meter_plan), *([_tempo_line(tempo_ev)] if tempo_ev else []), "", "STILE BASSO / ARMONIA", _style_line(g_used or GENRES[genre]), "", "ANALISI TONALE", f"   Tonica rilevata: {NOTE_NAMES[root]}", f"   Scala: {' - '.join([NOTE_NAMES[(root + i) % 12] for i in scale])}", f"   Intervalli: {scale}", ""])
    g = g_used or GENRES[genre]
    report.extend(["PATTERN RITMICI (16 step, adattati ai gruppi del metro)", f"   Kick (GM 36):  {''.join(['#' if x else '.' for x in g['kick']])}", f"   Snare (GM 38): {''.join(['#' if x else '.' for x in g.get('snare', [0]*16)])}"])
    if 'clap' in g: report.append(f"   Clap (GM 39):  {''.join(['#' if x else '.' for x in g['clap']])}")
    report.extend([f"   Hat (GM 42):   {''.join('.' if not x else ('+' if x == 3 else '#') for x in g['hat'])}  (+ = ghost)", f"   Bass:          {''.join(['#' if x else '.' for x in g['bass']])}", f"   Ghost snare: {''.join(['#' if x else '.' for x in g.get('ghost', [0]*16)])}", f"   Swing: {g['swing'] * 100:.0f}%", f"   Densità Arp: {g['arp_density'] * 100:.0f}%", "", "STRUTTURA DEL GENERE (ingressi/uscite per strati)", *_structure_report(bars, g.get('timeline'), seed), "", "TRACCE OUTPUT"])
    track_idx = 1
    for track_key in tracks.keys():
        if track_key in DRUM_TRACK_NAMES: report.append(f"   {track_idx}. {DRUM_TRACK_NAMES[track_key]} (Canale 10 - GM Drum Map)")
        elif track_key.startswith('instrument_'): report.append(f"   {track_idx}. {track_key} (Canale melodico)")
        else: report.append(f"   {track_idx}. {track_key.replace('_', ' ').title()} (Canale melodico)")
        track_idx += 1
    report.extend(["", "STATISTICHE MIDI", f"   Note totali generate: {sum(1 for events in tracks.values() for e in events if e['type'] == 'on')}", f"   Tracce MIDI: {len(tracks) + 1}", "", *guide_report_block(genre, tracks), "NOTE PER LOGIC PRO", "   - Apri con File > Apri (non Importa): solo cosi' Logic carica anche marker, cambi di tempo e di metro; se importi in un progetto esistente rispondi Si' a \"importa informazioni di tempo\", altrimenti le battute non coincidono", "   - Intro e outro seguono la timeline del genere (di solito pochi strati, per il mix DJ)", "   - Ogni traccia ha nome e program change al tick 0", *(["   - Automazioni CC74 (filtro): mappa CC74 sul cutoff del synth di ogni traccia; gli strati che entrano aprono il filtro in 4 battute, il build lo apre fino in fondo"] if cc_markers[0] else []), *(["   - Marker di sezione nel file: in Logic li trovi nella Marker List (Navigate > Open Marker List) e sulla timeline, con gli strati che entrano"] if cc_markers[1] else []), *(["   - Transizioni: crash (nota 49) e reverse cymbal (nota 119) sono nella traccia Crash / FX; se il tuo drum kit non mappa la 119 sostituiscila con un riser. Prima del drop, nei generi forti, c'e' un beat di pausa"] if any(e.get('pitch') in (49, 119) for k_ in ('drum_fx', 'drums') for e in tracks.get(k_, [])) else []), "   - Batteria su canale 10: assegna Drum Kit Designer se necessario", "", "=" * 60, "Generato con MIDI Forge Universale | 100% Free & Open Source", "=" * 60])
    return "\n".join(report)

def render_midi_player(tracks, bpm):
    all_notes_with_dur = []
    for events in tracks.values(): 
        all_notes_with_dur.extend(_compute_note_durations(events))
    
    notes_json = json.dumps([{'tick': n['tick'], 'dur': n['dur'], 'pitch': n['pitch'], 'vel': n['vel'], 'channel': n['channel']} for n in all_notes_with_dur])
    
    # F-string con parentesi graffe correttamente raddoppiate per JS/CSS
    html_player = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <script src="https://cdnjs.cloudflare.com/ajax/libs/tone/14.8.49/Tone.js"></script>
        <style>
            body {{ font-family: -apple-system, BlinkMacSystemFont, sans-serif; margin: 0; padding: 15px; background: #0e1117; color: #fafafa; }}
            .player {{ background: #1a1d23; border-radius: 12px; padding: 20px; box-shadow: 0 4px 12px rgba(0,0,0,0.3); }}
            .title {{ font-size: 14px; font-weight: 600; margin-bottom: 12px; }}
            .controls {{ display: flex; gap: 10px; align-items: center; margin-bottom: 15px; }}
            button {{ background: #ff4b4b; color: white; border: none; padding: 10px 20px; border-radius: 8px; cursor: pointer; font-weight: 600; }}
            button:hover {{ background: #ff6b6b; }}
            .status {{ font-size: 13px; color: #aaa; }}
        </style>
    </head>
    <body>
        <div class="player">
            <div class="title">Anteprima MIDI (con durate reali)</div>
            <div class="controls">
                <button id="playBtn" onclick="togglePlay()">Play</button>
                <button onclick="stop()">Stop</button>
                <span class="status" id="status">Pronto - {bpm} BPM</span>
            </div>
        </div>
        <script>
            const notes = {notes_json};
            let isPlaying = false;
            let synths = {{}};
            let scheduledEvents = [];
            
            async function togglePlay() {{
                if (isPlaying) {{ stop(); return; }}
                await Tone.start();
                try {{
                    const ticksPerSecond = ({TICKS_BEAT} * {bpm}) / 60;
                    for (let ch = 0; ch < 16; ch++) {{
                        if (ch === {DRUM_CH}) {{
                            synths[ch] = {{
                                kick: new Tone.MembraneSynth().toDestination(),
                                snare: new Tone.NoiseSynth({{ noise: {{ type: 'white' }}, envelope: {{ attack: 0.001, decay: 0.2, sustain: 0 }} }}).toDestination(),
                                hat: new Tone.MetalSynth({{ envelope: {{ attack: 0.001, decay: 0.05, release: 0.01 }}, harmonicity: 5.1, modulationIndex: 32, resonance: 4000, octaves: 1.5 }}).toDestination(),
                                clap: new Tone.NoiseSynth({{ noise: {{ type: 'pink' }}, envelope: {{ attack: 0.001, decay: 0.15, sustain: 0 }} }}).toDestination()
                            }};
                        }} else {{
                            synths[ch] = new Tone.PolySynth(Tone.Synth).toDestination();
                            synths[ch].set({{ oscillator: {{ type: 'triangle' }}, envelope: {{ attack: 0.02, decay: 0.3, sustain: 0.2, release: 0.5 }} }});
                        }}
                    }}
                    notes.forEach(note => {{
                        const timeInSeconds = note.tick / ticksPerSecond;
                        const durInSeconds = note.dur / ticksPerSecond;
                        if (note.channel === {DRUM_CH}) {{
                            scheduledEvents.push(
                                Tone.getTransport().schedule(time => {{
                                    if (note.pitch === {GM_KICK}) synths[{DRUM_CH}].kick.triggerAttackRelease('C1', durInSeconds, time, note.vel / 127);
                                    else if (note.pitch === {GM_SNARE}) synths[{DRUM_CH}].snare.triggerAttackRelease(durInSeconds, time, note.vel / 127);
                                    else if (note.pitch === {GM_CLAP}) synths[{DRUM_CH}].clap.triggerAttackRelease(durInSeconds, time, note.vel / 127);
                                    else if (note.pitch === {GM_HAT_CLOSED} || note.pitch === {GM_HAT_OPEN} || note.pitch === {GM_RIDE} || note.pitch === 44) synths[{DRUM_CH}].hat.triggerAttackRelease('C3', durInSeconds, time, note.vel / 127);
                                }}, timeInSeconds)
                            );
                        }} else {{
                            const noteName = Tone.Frequency(note.pitch, 'midi').toNote();
                            scheduledEvents.push(
                                Tone.getTransport().schedule(time => {{
                                    synths[note.channel].triggerAttackRelease(noteName, durInSeconds, time, note.vel / 127);
                                }}, timeInSeconds)
                            );
                        }}
                    }});
                    Tone.getTransport().start();
                    isPlaying = true;
                    document.getElementById('playBtn').textContent = 'Pause';
                    document.getElementById('status').textContent = 'In riproduzione...';
                }} catch (e) {{
                    document.getElementById('status').textContent = 'Errore: ' + e.message;
                }}
            }}
            
            function stop() {{
                Tone.getTransport().stop();
                scheduledEvents.forEach(id => Tone.getTransport().clear(id));
                scheduledEvents = [];
                isPlaying = false;
                document.getElementById('playBtn').textContent = 'Play';
                document.getElementById('status').textContent = 'Pronto - {bpm} BPM';
            }}
        </script>
    </body>
    </html>
    """
    _show_html(html_player, 150)

# ================= INTERFACCIA STREAMLIT =================

if 'generated' not in st.session_state:
    st.session_state.generated = {'tracks': None, 'root': None, 'scale': None, 'headers': None, 'bars': None, 'bpm': None, 'midi_bytes': None, 'report_text': '', 'label': None, 'mode': None, 'submode': None, 'genre': None, 'duration_mode': None, 'duration_seconds': None, 'original_filename': None}

st.title("MIDI Forge Universale")
st.markdown("Trasforma qualsiasi file MIDI in 50+ generi musicali. Ogni genere ha la sua struttura a strati, con ingressi e uscite graduali (intro DJ, groove, main, breakdown, outro)")

col1, col2 = st.columns([1, 1])

like_profile = None
with col1:
    source = st.radio("Sorgente", ["Da un MIDI caricato", "Da zero (senza MIDI)"], horizontal=True, key='source')
    scratch = source.startswith("Da zero")
    if scratch:
        uploaded_file = None
        key_choice = st.selectbox("Tonalità", ["Random"] + NOTE_NAMES, key='key_choice')
        scale_choice = st.selectbox("Scala", ["Random"] + list(SCALES.keys()), key='scale_choice', help="Random: maggiore o minore in base al genere (dati Lakh dove disponibili)")
        mode = st.selectbox("Modalità Principale", ["minimal", "multitrack"], format_func=lambda x: {"minimal": "Minimal (3 tracce)", "multitrack": "Multitraccia (7+ tracce)"}[x], key='mode')
        submode = "generate" if mode == "minimal" else "generative"
    else:
        uploaded_file = st.file_uploader("Carica il tuo file MIDI (.mid o .midi), oppure un audio (.wav .mp3 .flac) per \u00abBrano simile\u00bb", type=["mid", "midi", "wav", "mp3", "flac", "ogg", "m4a"])
        mode = st.selectbox("Modalità Principale", ["minimal", "multitrack"], format_func=lambda x: {"minimal": "Minimal (3 tracce)", "multitrack": "Multitraccia (7+ tracce)"}[x], key='mode')
        if mode == "minimal":
            submode = st.selectbox("Sotto-modalità", ["extract", "generate"], format_func=lambda x: {"extract": "Remix (riarrangia le note originali)", "generate": "Nuovo tema (dalle note originali)"}[x], key='submode_minimal')
        else:
            submode = st.selectbox("Sotto-modalità", ["faithful", "generative", "like"], format_func=lambda x: {"faithful": "Faithful (fedele all'originale)", "generative": "Generative (solo tonalità, da zero)", "like": "Brano simile (analizza groove, accordi e struttura)"}[x], key='submode_multitrack')
            if submode == "like" and uploaded_file is not None:
                _lk = (uploaded_file.name, uploaded_file.size)
                if st.session_state.get('_like_key') != _lk:
                    try:
                        with st.spinner("Analisi in corso..."): st.session_state['_like_prof'], st.session_state['_like_err'] = profile_from_upload(uploaded_file.name, uploaded_file.getvalue()), None
                    except Exception as _e: st.session_state['_like_prof'], st.session_state['_like_err'] = None, str(_e)
                    st.session_state['_like_key'] = _lk
                like_profile = st.session_state.get('_like_prof')
                if st.session_state.get('_like_err'): st.error(f"Analisi del MIDI non riuscita: {st.session_state['_like_err']}")
                elif like_profile:
                    with st.expander("Profilo del MIDI analizzato", expanded=True):
                        st.code("\n".join(profile_summary(like_profile)), language=None)
                        st.caption("BPM, tonalità, giri di accordi, groove e struttura vengono dal MIDI; melodie e variazioni le genera il motore col seed. Il genere scelto a destra dà lo stile e i suoni.")
    split_drums = st.checkbox("Batteria su tracce separate (Kick / Snare / Hat / Clap)", value=True) if mode == "multitrack" else False
    auto_cc = st.checkbox("Automazioni filtro (CC74), glide e movimento del basso", value=True)
    add_markers = st.checkbox("Marker di sezione nel MIDI", value=True)
    use_trans = st.checkbox("Transizioni (crash, reverse, pausa prima del drop, fill)", value=True)
    rev_note = st.selectbox("Nota del reverse cymbal", [119, 57, None], format_func=lambda n: {119: "119 - Reverse Cymbal (Roland GS)", 57: "57 - Crash 2 (GM)", None: "Nessuno"}[n]) if use_trans else GM_REVERSE
    use_human = st.checkbox("Humanize (micro-timing e velocity nei generi organici)", value=True)
    drum_kit_choice = st.selectbox("Kit batteria (program change)", ["Auto per genere"] + [f"{k} - {v}" for k, v in DRUM_KITS.items()], help="Logic carica il kit corrispondente al program GM della traccia drum")
    PROG_OPTS['drum_override'] = None if drum_kit_choice == 'Auto per genere' else int(drum_kit_choice.split(' - ')[0])
    use_genre_programs = st.checkbox("Strumenti Logic diversi per genere (program GM scelti tra le patch verificate)", value=True)
    PROG_OPTS['genre'] = use_genre_programs
    PROG_OPTS['match'] = st.checkbox("Abbina il plug-in della guida (ES2, Alchemy, Retro Synth, Sculpture) quando esiste una patch adatta", value=True)
    use_preset_names = st.checkbox("Nome traccia con il preset della guida Logic (es. \"Bass - Retro Synth (Deep Bass)\")", value=False)

with col2:
    with st.expander("Timeline personalizzate (JSON)"):
        _up = st.file_uploader("Carica timeline modificate (.json)", type=["json"], key="tl_json")
        if _up is not None:
            try: st.success(f"Timeline applicate a {apply_timelines(json.loads(_up.getvalue().decode('utf-8')))} generi")
            except Exception as _e: st.error(f"JSON non valido: {_e}")
        st.download_button("Scarica le timeline attuali (JSON)", data=timelines_to_json(), file_name="midi_forge_timelines.json", mime="application/json")
        if TIMELINE_FILE_MSG: st.caption(TIMELINE_FILE_MSG)
        if CORPUS_FILE_MSG: st.caption(CORPUS_FILE_MSG)
        if GUIDE_FILE_MSG: st.caption(GUIDE_FILE_MSG)
        st.caption("Formato: {\"deep\": [[\"Intro DJ\", 16, \"kick hat pad\"], ...]}. Strati: " + " ".join(LAYER_ORDER) + ". Un file midi_forge_timelines.json accanto allo script viene caricato in automatico.")
    genre_list = sorted(GENRES.keys(), key=lambda k: _ascii(GENRE_LABELS.get(k, k)).lower())   # ordine alfabetico per nome
    st.session_state.setdefault('genre', 'techno')
    genre = st.selectbox("Genere Musicale", genre_list, format_func=lambda k: GENRE_LABELS.get(k, k), key='genre')
    g_defaults = profile_genre(GENRES[genre], like_profile) if like_profile else GENRES[genre]
    st.caption('Struttura tipica (' + str(g_defaults['bars_default']) + ' battute):' + _structure_line(g_defaults['bars_default'], g_defaults.get('timeline')))
    with st.expander("Anteprima struttura e strati"):
        _off = st.multiselect("Spegni questi strati in tutto il brano", [t for t in LAYER_ORDER if t != 'event'], key=f"off_{genre}")
        st.table(timeline_table([(n, b, ls - set(_off)) for n, b, ls in g_defaults['timeline']]))
        st.caption("Le lunghezze valgono per la durata di default: con un altro numero di battute, o col seed, le sezioni scalano in proporzione.")
    g_run = dict(g_defaults, timeline=[(n, b, frozenset(ls - set(_off))) for n, b, ls in g_defaults['timeline']])
    if g_defaults.get('meter'):
        st.caption('Metro: ' + ' | '.join(g_defaults['meter']) + ' (ciclo per battuta). Con Remix/Faithful resta 4/4, come il MIDI originale.')
    col_bpm1, col_bpm2 = st.columns(2)
    with col_bpm1:
        use_default_bpm = st.checkbox("BPM Automatico (varia col seed, nel range del genere)", value=True)
        bpm = st.number_input("BPM", min_value=40, max_value=300, value=g_defaults['bpm_default'], disabled=use_default_bpm)
    with col_bpm2:
        duration_mode = st.radio("Durata traccia", ["Battute", "Minuti:Secondi"], horizontal=True)
        if duration_mode == "Battute":
            use_default_bars = st.checkbox("Battute Automatiche", value=True)
            bars = st.number_input("Battute", min_value=min(16, min_bars(g_defaults)), max_value=512, step=timeline_unit(g_defaults['timeline']), value=g_defaults['bars_default'], disabled=use_default_bars)
            duration_seconds = None
        else:
            col_min, col_sec = st.columns(2)
            with col_min:
                minutes = st.number_input("Minuti", min_value=0, max_value=30, value=3)
            with col_sec:
                seconds = st.number_input("Secondi", min_value=0, max_value=59, value=0)
            duration_seconds = (minutes * 60) + seconds
            bars = None
    st.session_state.setdefault('seed', 42)
    seed = st.number_input("Seed", min_value=1, max_value=99999, key='seed', help="Stesso seed = stesso brano (utile per ritrovarne uno). Per averne uno diverso usa il pulsante Rigenera.")

st.markdown("---")

def _regen():
    """Rigenera: nuovo seed casuale (SystemRandom, indipendente dal random.seed del generatore) e generazione immediata."""
    st.session_state['seed'] = random.SystemRandom().randint(1, 99999)
    st.session_state['_regen_run'] = True

def _fav_id(e):
    return (e.get('genre'), e.get('mode'), e.get('submode'), e.get('seed'), e.get('key_choice'), e.get('scale_choice'), e.get('source'))

def _fav_path():
    try:
        return Path(__file__).with_name('midi_forge_favorites.json')
    except NameError:
        return None

def _fav_load():
    p = _fav_path()
    try:
        if p and p.exists(): return [x for x in json.loads(p.read_text(encoding='utf-8')) if isinstance(x, dict) and 'seed' in x and 'genre' in x]
    except Exception: pass
    return []

def _fav_save(favs):
    """Salva su file solo se midi_forge_favorites.json esiste gia' accanto allo script (opt-in: su un'app pubblica il file sarebbe condiviso da tutti)."""
    p = _fav_path()
    try:
        if p and p.exists(): p.write_text(json.dumps(favs, ensure_ascii=False, indent=1), encoding='utf-8')
    except Exception: pass

def _fav_add(e):
    if not e: return
    favs = [x for x in st.session_state.get('favorites', []) if _fav_id(x) != _fav_id(e)]
    favs.insert(0, dict(e)); st.session_state['favorites'] = favs[:100]; _fav_save(st.session_state['favorites'])

def _fav_del(i):
    favs = list(st.session_state.get('favorites', []))
    if 0 <= i < len(favs): favs.pop(i)
    st.session_state['favorites'] = favs; _fav_save(favs)

def _fav_restore(e):
    """Ripristina le impostazioni del brano (sorgente, modalita', genere, tonalita', scala, seed) e rigenera subito."""
    for k_ui in ('source', 'mode', 'genre', 'seed', 'key_choice', 'scale_choice'):
        if e.get(k_ui) is not None: st.session_state[k_ui] = e[k_ui]
    if e.get('submode'): st.session_state['submode_minimal' if e.get('mode') == 'minimal' else 'submode_multitrack'] = e['submode']
    st.session_state['_regen_run'] = True

def _preset_label(e):
    extra = f" - {e['key_choice']} {e['scale_choice']}" if e.get('key_choice') not in (None, 'Random') else ''
    return f"{GENRE_LABELS.get(e['genre'], e['genre'])} - seed {e['seed']} - {e.get('mode')}/{e.get('submode')}{extra}"

_bc1, _bc2 = st.columns([3, 1])
_gen_clicked = _bc1.button("Genera MIDI", type="primary", use_container_width=True)
_bc2.button("Rigenera 🎲", use_container_width=True, on_click=_regen, help="Brano diverso: sceglie un nuovo seed e rigenera subito con le stesse impostazioni")
_regen_flag = st.session_state.pop('_regen_run', False)
if _gen_clicked or _regen_flag:
    if not scratch and not uploaded_file:
        st.error("Carica prima un file MIDI!")
    elif (not scratch) and uploaded_file.name.lower().endswith(AUDIO_EXT) and not (mode == "multitrack" and submode == "like"):
        st.error("Un file audio si usa solo con Multitraccia \u2192 Brano simile.")
    else:
        with st.spinner("Generazione in corso..."):
            try:
                if scratch:
                    rng = random.Random(seed)
                    s_root = rng.randrange(12) if key_choice == "Random" else NOTE_NAMES.index(key_choice)
                    s_name = random_scale_for_genre(genre, rng) if scale_choice == "Random" else scale_choice
                    dna, file_bytes, notes_data = (s_root, SCALES[s_name]), None, []
                    src_name = f"da zero ({NOTE_NAMES[s_root]} {s_name})"
                elif mode == "multitrack" and submode == "like":
                    if not like_profile: raise ValueError("Analisi del MIDI non riuscita: scegli un altro file.")
                    dna, file_bytes, notes_data = (like_profile['tonic'], SCALES[like_profile['scale']]), None, []
                    src_name = f"{uploaded_file.name} (profilo: {NOTE_NAMES[like_profile['tonic']]} {'minore' if like_profile['mode'] == 'min' else 'maggiore'})"
                else:
                    dna = None
                    file_bytes = io.BytesIO(uploaded_file.getvalue())
                    notes_data = extract_notes(file_bytes)
                    src_name = uploaded_file.name
                _like = bool(like_profile) and mode == "multitrack" and submode == "like"
                if not scratch and not _like and not notes_data:
                    st.error("Il file MIDI non contiene note melodiche (i canali batteria vengono ignorati).")
                else:
                    final_bpm = int(round(like_profile['bpm'])) if (_like and use_default_bpm) else (_default_bpm(genre, g_defaults, seed) if use_default_bpm else bpm)
                    if duration_mode == "Minuti:Secondi" and duration_seconds:
                        odd_ok = uses_odd_meter(mode, submode, bool(notes_data))
                        _plan = g_defaults.get('tempo_plan') if use_default_bpm else None
                        if _plan and len(_plan) == len(g_defaults['timeline']):
                            raw_bars = g_defaults['bars_default'] * duration_seconds / sum(b_ * 240 / bp_ for (_n, b_, _l), bp_ in zip(g_defaults['timeline'], _plan))
                        else:
                            raw_bars = (duration_seconds * final_bpm) / 60 * 4 / avg_bar_sixteenths(g_defaults, odd_ok)
                        _u = timeline_unit(g_defaults['timeline'])
                        final_bars = int(round(raw_bars / _u) * _u)  # arrotonda all'unita' della struttura
                        final_bars = max(min_bars(g_defaults), final_bars)
                        st.info(f"Durata calcolata: {final_bars} battute (per coprire ~{duration_seconds} secondi a {final_bpm} BPM)")
                    else:
                        final_bars = g_defaults['bars_default'] if use_default_bars else bars

                    _u = timeline_unit(g_defaults['timeline'])
                    norm_bars = max(min_bars(g_defaults), (int(final_bars) // _u) * _u)
                    if norm_bars != final_bars:
                        st.info(f"Battute allineate alla struttura del genere: {norm_bars}")
                        final_bars = norm_bars

                    if mode == "minimal":
                        tracks, root, scale = generate_minimal(notes_data, dict(g_run, transitions=use_trans, humanize=use_human, reverse_note=rev_note), submode, final_bars, seed, dna=dna)
                        headers = {}
                    else:
                        requested_bars = final_bars
                        if scratch or _like:
                            tracks, root, scale, headers, final_bars = generate_from_scratch(dict(g_run, transitions=use_trans, humanize=use_human, reverse_note=rev_note), dna, final_bars, seed, split_drums)
                        else:
                            file_bytes.seek(0)
                            tracks, root, scale, headers, final_bars = generate_multitrack(file_bytes, dict(g_run, transitions=use_trans, humanize=use_human, reverse_note=rev_note), submode, final_bars, seed, split_drums)
                        if final_bars != requested_bars:
                            st.info(f"Durata allineata: {final_bars} battute (richieste: {requested_bars})")

                    label = f"{genre} - {mode}/{submode}"
                    meter_plan = plan_meter(g_run, final_bars, uses_odd_meter(mode, submode, bool(notes_data)), seed)
                    _, sections_now = compute_structure(final_bars, g_run.get('timeline'), seed)
                    use_cc = auto_cc and not (mode == 'multitrack' and submode == 'faithful')   # in Faithful le tracce sono quelle originali
                    automation = build_automation(sections_now, meter_plan, tracks, g_defaults.get('bass_style'), slow=bool(g_defaults.get('filter_slow'))) if use_cc else None
                    markers = section_markers(sections_now, meter_plan) if add_markers else None
                    tempo_ev = tempo_events(g_run, sections_now, meter_plan) if use_default_bpm else None
                    midi_buffer = build_midi_file(tracks, final_bpm, mode, submode, headers, label=label, key_name=_compute_key_signature(root, scale), meter_plan=meter_plan, automation=automation, markers=markers, tempo_events=tempo_ev, preset_names=guide_preset_names(genre, tracks) if use_preset_names else None, drum_program=auto_drum_program(genre) if drum_kit_choice == 'Auto per genere' else int(drum_kit_choice.split(' - ')[0]), genre=genre)
                    report_text = generate_report(tracks, genre, mode, submode, final_bpm, final_bars, seed, root, scale, duration_mode, duration_seconds, src_name, meter_plan, vary_genre(g_run, seed, genre), (bool(use_cc), bool(add_markers)), tempo_ev)

                    _preset = {'genre': genre, 'mode': mode, 'submode': submode, 'seed': int(seed), 'source': source, 'key_choice': globals().get('key_choice', 'Random'), 'scale_choice': globals().get('scale_choice', 'Random'), 'bpm': final_bpm}
                    st.session_state.generated = {
                        'tracks': tracks, 'root': root, 'scale': scale, 'headers': headers,
                        'bars': final_bars, 'bpm': final_bpm, 'midi_bytes': midi_buffer.getvalue(),
                        'report_text': report_text, 'label': label, 'mode': mode,
                        'submode': submode, 'genre': genre, 'duration_mode': duration_mode,
                        'duration_seconds': duration_seconds, 'original_filename': src_name, 'seed': seed, 'preset': _preset
                    }
                    st.session_state['seed_history'] = ([_preset] + [x for x in st.session_state.get('seed_history', []) if _fav_id(x) != _fav_id(_preset)])[:10]
                    if tempo_ev or any(m_['key'] != '4/4' for m_ in meter_plan):
                        st.info("Questo brano ha cambi di metro o di tempo: in Logic aprilo con File > Apri (Cmd+O). Se lo importi in un progetto esistente, rispondi Si' a 'importa informazioni di tempo', altrimenti le battute non coincidono.")
                    st.success(f"Completato! (Tonica: {NOTE_NAMES[root]}, BPM: " + (f"variabile {min(b_ for _t, b_ in tempo_ev)}-{max(b_ for _t, b_ in tempo_ev)}" if tempo_ev else str(final_bpm)) + f", Seed: {seed})")
            except Exception as e:
                st.error(f"Errore: {e}")
                with st.expander("Dettagli tecnici"):
                    st.exception(e)

g = st.session_state.generated
if g and g.get('midi_bytes') is not None and g.get('report_text'):
    st.markdown("### Anteprima")
    render_midi_player(g['tracks'], g['bpm'])
    col_dl1, col_dl2 = st.columns(2)
    with col_dl1:
        st.download_button(label="Scarica MIDI", data=g['midi_bytes'], file_name=f"midi_forge_{g['genre']}_{g['mode']}_{g['submode']}_seed{g.get('seed', '')}.mid", mime="audio/midi", use_container_width=True)
    with col_dl2:
        st.download_button(label="Scarica Report TXT", data=g['report_text'].encode('utf-8'), file_name=f"report_{g['genre']}_{g['mode']}_{g['submode']}_seed{g.get('seed', '')}.txt", mime="text/plain", use_container_width=True)
    if g.get('preset'):
        st.button("⭐ Mi piace (salva nei preferiti)", key="fav_add", on_click=_fav_add, args=(g['preset'],), use_container_width=True)
    with st.expander("Visualizza Report"):
        st.code(g['report_text'], language=None)
else:
    st.info("Carica un MIDI e clicca 'Genera' per iniziare.")

if 'favorites' not in st.session_state: st.session_state['favorites'] = _fav_load()
with st.expander(f"Preferiti ⭐ ({len(st.session_state['favorites'])})"):
    st.caption("Ogni preferito ricorda genere, modalita', tonalita', scala e seed: un clic e ritrovi lo stesso brano. Restano finche' l'app e' aperta: "
               "per conservarli scarica il JSON e ricaricalo la volta dopo. In locale, se accanto allo script crei un file midi_forge_favorites.json con dentro [], si salvano da soli.")
    _fv = st.session_state['favorites']
    for i_, e_ in enumerate(_fv):
        c1_, c2_ = st.columns([8, 1])
        c1_.button("⭐ " + _preset_label(e_), key=f"fav_{i_}", on_click=_fav_restore, args=(e_,), use_container_width=True)
        c2_.button("🗑", key=f"favdel_{i_}", on_click=_fav_del, args=(i_,))
    if _fv: st.download_button("Scarica i preferiti (JSON)", data=json.dumps(_fv, ensure_ascii=False, indent=1), file_name="midi_forge_favorites.json", mime="application/json")
    _fu = st.file_uploader("Carica preferiti (.json)", type=["json"], key="fav_json")
    if _fu is not None and st.session_state.get('_fav_imported') != (_fu.name, _fu.size):
        try:
            for x_ in reversed([x for x in json.loads(_fu.getvalue().decode('utf-8')) if isinstance(x, dict) and 'seed' in x and 'genre' in x]): _fav_add(x_)
            st.session_state['_fav_imported'] = (_fu.name, _fu.size); st.rerun()
        except Exception as e_:
            st.error(f"JSON dei preferiti non valido: {e_}")

if st.session_state.get('seed_history'):
    with st.expander("Cronologia (ultimi brani generati)"):
        for i_, h_ in enumerate(st.session_state['seed_history']):
            st.button(_preset_label(h_), key=f"hist_{i_}", on_click=_fav_restore, args=(h_,), use_container_width=True)
