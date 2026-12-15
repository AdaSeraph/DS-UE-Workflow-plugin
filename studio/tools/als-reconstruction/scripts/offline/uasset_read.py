"""Read-only UE5 .uasset reader: summary, name map, imports, exports, soft paths, tagged properties.

Observational tool. It never writes to a package. Where decoding is uncertain the raw size is kept
and the value is reported as {'_undecoded': <type>, 'size': n} instead of guessing.
Supports UE5 object versions 1008..1018 (old FPropertyTag < 1012, complete-type-name tags >= 1012).
"""
import json
import os
import struct
import sys

PKG_FILTER_EDITOR_ONLY = 0x80000000

# Structs serialized natively/binary (no tagged stream). Used when the tag does not say (old format, array/map elements).
NATIVE_STRUCTS = {
    'Vector', 'Vector3f', 'Vector3d', 'Vector2D', 'Vector2f', 'Vector4', 'Vector4f', 'Vector4d', 'Rotator', 'Rotator3f',
    'Rotator3d', 'Quat', 'Quat4f', 'Quat4d', 'Guid', 'Color', 'LinearColor', 'IntPoint', 'IntVector', 'IntVector2',
    'IntVector4', 'Box', 'Box2D', 'Box2f', 'Plane', 'Plane4f', 'Matrix', 'Matrix44f', 'DateTime', 'Timespan',
    'FrameNumber', 'SoftObjectPath', 'SoftClassPath', 'GameplayTagContainer', 'PerPlatformFloat', 'PerPlatformInt',
    'PerPlatformBool', 'PerPlatformFrameRate', 'TwoVectors', 'RichCurveKey', 'NavAgentSelector', 'Vector_NetQuantize',
    'Vector_NetQuantize10', 'Vector_NetQuantize100', 'Vector_NetQuantizeNormal', 'UniqueNetIdRepl', 'Int32Point',
    'SkeletalMeshSamplingLODBuiltData', 'FontData', 'MovieSceneFloatChannel', 'MovieSceneFrameRange', 'MovieSceneEvaluationKey',
    'SmartName', 'ColorMaterialInput', 'ScalarMaterialInput', 'VectorMaterialInput', 'Vector2MaterialInput', 'ExpressionInput',
    'MaterialAttributesInput', 'ShadingModelMaterialInput', 'SubstrateMaterialInput', 'RigVMGraphFunctionHeader',
    'SoftObjectPtr', 'TopLevelAssetPath', 'SimpleCurveKey', 'Bone',
}


class R:
    def __init__(self, data, pos=0):
        self.d = data
        self.p = pos

    def need(self, n):
        if self.p + n > len(self.d) or n < 0:
            raise ValueError(f'read past end @{self.p}+{n}')

    def u8(self):
        self.need(1); v = self.d[self.p]; self.p += 1; return v

    def i32(self):
        self.need(4); v = struct.unpack_from('<i', self.d, self.p)[0]; self.p += 4; return v

    def u32(self):
        self.need(4); v = struct.unpack_from('<I', self.d, self.p)[0]; self.p += 4; return v

    def i64(self):
        self.need(8); v = struct.unpack_from('<q', self.d, self.p)[0]; self.p += 8; return v

    def f32(self):
        self.need(4); v = struct.unpack_from('<f', self.d, self.p)[0]; self.p += 4; return v

    def f64(self):
        self.need(8); v = struct.unpack_from('<d', self.d, self.p)[0]; self.p += 8; return v

    def raw(self, n):
        self.need(n); v = self.d[self.p:self.p + n]; self.p += n; return v

    def fstring(self):
        n = self.i32()
        if n == 0:
            return ''
        if n > 0:
            if n > 1 << 20:
                raise ValueError('bad fstring len')
            s = self.raw(n)
            return s[:-1].decode('latin-1')
        n = -n
        if n > 1 << 20:
            raise ValueError('bad fstring len')
        s = self.raw(n * 2)
        return s[:-2].decode('utf-16-le', errors='replace')


class Package:
    def __init__(self, path):
        self.path = path
        self.d = open(path, 'rb').read()
        r = R(self.d)
        tag = r.u32()
        if tag != 0x9E2A83C1:
            raise ValueError('not a package')
        self.legacy = r.i32()
        if self.legacy != -4:
            r.i32()
        self.ue4 = r.i32()
        self.ue5 = r.i32() if self.legacy <= -8 else 0
        self.licensee = r.i32()
        if self.legacy <= -9:
            r.raw(20)
            self.total_header = r.i32()
        ncv = r.i32()
        r.raw(20 * ncv)
        if self.legacy > -9:
            self.total_header = r.i32()
        self.package_name = r.fstring()
        self.flags = r.u32()
        self.name_count = r.i32(); self.name_offset = r.i32()
        self.soft_count = self.soft_offset = 0
        if self.ue5 >= 1008:
            self.soft_count = r.i32(); self.soft_offset = r.i32()
        if not (self.flags & PKG_FILTER_EDITOR_ONLY):
            self.localization_id = r.fstring()
        r.i32(); r.i32()  # gatherable text
        self.export_count = r.i32(); self.export_offset = r.i32()
        self.import_count = r.i32(); self.import_offset = r.i32()
        self.editor_only = bool(self.flags & PKG_FILTER_EDITOR_ONLY)
        self._names()
        self._imports()
        self._exports()
        self._softpaths()

    # --- tables
    def _names(self):
        r = R(self.d, self.name_offset)
        self.names = []
        for _ in range(self.name_count):
            self.names.append(r.fstring())
            r.u32()  # hashes

    def name(self, idx, num=0):
        if idx < 0 or idx >= len(self.names):
            raise ValueError(f'bad name idx {idx}')
        n = self.names[idx]
        return n if num == 0 else f'{n}_{num - 1}'

    def fname(self, r):
        i = r.i32(); n = r.i32()
        return self.name(i, n)

    def _imports(self):
        r = R(self.d, self.import_offset)
        self.imports = []
        for _ in range(self.import_count):
            cp = self.fname(r); cn = self.fname(r); outer = r.i32(); on = self.fname(r)
            pn = None
            if not self.editor_only and self.ue4 >= 520:
                pn = self.fname(r)
            if self.ue5 >= 1003:
                r.i32()
            self.imports.append({'class_package': cp, 'class': cn, 'outer': outer, 'name': on, 'package_name': pn})

    def _exports(self):
        r = R(self.d, self.export_offset)
        self.exports = []
        for _ in range(self.export_count):
            e = {}
            e['class_index'] = r.i32(); e['super_index'] = r.i32(); e['template_index'] = r.i32()
            e['outer'] = r.i32(); e['name'] = self.fname(r); e['flags'] = r.u32()
            e['serial_size'] = r.i64(); e['serial_offset'] = r.i64()
            r.i32(); r.i32(); r.i32()
            if self.ue5 < 1005:
                r.raw(16)
            if self.ue5 >= 1006:
                r.i32()
            r.u32(); r.i32(); e['is_asset'] = r.i32()
            if self.ue5 >= 1003:
                r.i32()
            r.raw(20)
            e['script_start'] = e['script_end'] = None
            if self.ue5 >= 1010:
                e['script_start'] = r.i64(); e['script_end'] = r.i64()
            self.exports.append(e)

    def _softpaths(self):
        self.softpaths = []
        if not self.soft_count:
            return
        r = R(self.d, self.soft_offset)
        for _ in range(self.soft_count):
            pk = self.fname(r); an = self.fname(r); sub = r.fstring()
            self.softpaths.append(f'{pk}.{an}' + (f':{sub}' if sub else ''))

    # --- references
    def obj_path(self, idx, depth=0):
        if idx == 0 or depth > 32:
            return None
        if idx < 0:
            imp = self.imports[-idx - 1]
            outer = self.obj_path(imp['outer'], depth + 1)
            return f"{outer}.{imp['name']}" if outer else imp['name']
        exp = self.exports[idx - 1]
        outer = self.obj_path(exp['outer'], depth + 1)
        return f"{outer}.{exp['name']}" if outer else f"{self.package_name}.{exp['name']}"

    def class_of(self, idx):
        if idx == 0:
            return 'Class'
        if idx < 0:
            return self.imports[-idx - 1]['name']
        return self.exports[idx - 1]['name']

    def import_class(self, idx):
        return self.imports[-idx - 1]['class'] if idx < 0 else None

    # --- tagged properties
    def read_type_name(self, r):
        nodes = []
        remaining = 1
        while remaining > 0:
            n = self.fname(r); c = r.i32()
            if c < 0 or c > 64:
                raise ValueError('bad type inner count')
            nodes.append((n, c))
            remaining += c - 1
        # rebuild tree
        pos = [0]

        def build():
            n, c = nodes[pos[0]]; pos[0] += 1
            return (n, [build() for _ in range(c)])
        return build()

    @staticmethod
    def type_str(t):
        n, ch = t
        return n + ('(' + ','.join(Package.type_str(c) for c in ch) + ')' if ch else '')

    def read_tags(self, r, end, depth, top=False):
        out = {}
        new = self.ue5 >= 1012
        guard = 0
        while r.p < end:
            guard += 1
            if guard > 5000:
                raise ValueError('too many tags')
            name = self.fname(r)
            if name == 'None':
                break
            if new:
                t = self.read_type_name(r)
                size = r.i32()
                flags = r.u8()
                aidx = r.i32() if flags & 0x01 else 0
                if flags & 0x02:
                    r.raw(16)
                if flags & 0x04:
                    ext = r.u8()
                    if ext & 0x02:
                        r.u8(); r.u32()
                boolval = bool(flags & 0x10)
                native = bool(flags & 0x08)
            else:
                tname = self.fname(r)
                size = r.i32(); aidx = r.i32()
                ch = []
                boolval = False
                native = None
                if tname == 'StructProperty':
                    sn = self.fname(r); r.raw(16); ch = [(sn, [])]
                elif tname == 'BoolProperty':
                    boolval = bool(r.u8())
                elif tname in ('ByteProperty', 'EnumProperty'):
                    ch = [(self.fname(r), [])]
                elif tname in ('ArrayProperty', 'SetProperty', 'OptionalProperty'):
                    ch = [(self.fname(r), [])]
                elif tname == 'MapProperty':
                    ch = [(self.fname(r), []), (self.fname(r), [])]
                if r.u8():
                    r.raw(16)
                if self.ue5 >= 1011:
                    ext = r.u8()
                    if ext & 0x02:
                        r.u8(); r.u32()
                t = (tname, ch)
            start = r.p
            key = name if aidx == 0 else f'{name}[{aidx}]'
            try:
                if t[0] == 'BoolProperty':
                    val = boolval
                else:
                    val = self.read_value(R(self.d, start), t, size, depth, native, top_size=size)
            except Exception as ex:  # keep going: skip by size
                val = {'_undecoded': self.type_str(t), 'size': size, 'err': str(ex)[:80]}
            r.p = start + size
            out[key] = val
        return out

    def struct_name(self, t):
        # new format: StructProperty(Name(/Script/Pkg)) ; old: StructProperty(Name)
        return t[1][0][0] if t[1] else '?'

    def read_value(self, r, t, size, depth, native=None, top_size=None):
        tn = t[0]
        if tn == 'IntProperty': return r.i32()
        if tn == 'UInt32Property': return r.u32()
        if tn == 'Int64Property': return r.i64()
        if tn == 'UInt64Property': return struct.unpack('<Q', r.raw(8))[0]
        if tn == 'Int16Property': return struct.unpack('<h', r.raw(2))[0]
        if tn == 'UInt16Property': return struct.unpack('<H', r.raw(2))[0]
        if tn == 'Int8Property': return struct.unpack('<b', r.raw(1))[0]
        if tn == 'FloatProperty': return round(r.f32(), 6)
        if tn == 'DoubleProperty': return round(r.f64(), 6)
        if tn == 'BoolProperty': return bool(r.u8())
        if tn == 'NameProperty': return self.fname(r)
        if tn == 'StrProperty': return r.fstring()
        if tn == 'EnumProperty': return self.fname(r)
        if tn == 'ByteProperty':
            en = t[1][0][0] if t[1] else 'None'
            if size == 1 or en == 'None':
                return r.u8()
            return self.fname(r)
        if tn in ('ObjectProperty', 'ClassProperty', 'WeakObjectProperty', 'LazyObjectProperty', 'InterfaceProperty',
                  'ObjectPtrProperty', 'ClassPtrProperty'):
            if tn == 'LazyObjectProperty':
                r.raw(16); return '<lazy>'
            return {'ref': self.obj_path(r.i32())}
        if tn in ('SoftObjectProperty', 'SoftClassProperty'):
            return {'soft': self.read_softpath(r)}
        if tn == 'StructProperty':
            sn = self.struct_name(t)
            return self.read_struct(r, sn, size, depth, native)
        if tn in ('ArrayProperty', 'SetProperty'):
            inner = t[1][0] if t[1] else ('?', [])
            if tn == 'SetProperty':
                nrem = r.i32()
                for _ in range(nrem):
                    self.read_elem(r, inner, depth, None)
            n = r.i32()
            if n < 0 or n > 100000:
                raise ValueError('bad array count')
            if inner[0] == 'StructProperty' and self.ue5 < 1012 and tn == 'ArrayProperty':
                # inner tag
                self.fname(r); self.fname(r); isz = r.i32(); r.i32(); sn = self.fname(r); r.raw(16)
                if r.u8(): r.raw(16)
                if self.ue5 >= 1011:
                    ext = r.u8()
                    if ext & 0x02: r.u8(); r.u32()
                return self._read_struct_array(r, sn, n, isz, depth)
            if inner[0] == 'BoolProperty':
                return [bool(r.u8()) for _ in range(n)]
            if inner[0] == 'ByteProperty' and (not inner[1] or inner[1][0][0] == 'None'):
                return list(r.raw(n)) if n <= 64 else {'_bytes': n}
            return [self.read_elem(r, inner, depth, None) for _ in range(n)]
        if tn == 'MapProperty':
            kt, vt = t[1][0], t[1][1]
            nrem = r.i32()
            for _ in range(nrem):
                self.read_elem(r, kt, depth, None)
            n = r.i32()
            if n < 0 or n > 100000:
                raise ValueError('bad map count')
            items = []
            for _ in range(n):
                k = self.read_elem(r, kt, depth, None)
                v = self.read_elem(r, vt, depth, None)
                items.append([k, v])
            return {'_map': items}
        if tn == 'TextProperty':
            return self.read_text(r)
        return {'_undecoded': self.type_str(t), 'size': size}

    def _read_struct_array(self, r, sn, n, isz, depth):
        out = []
        end = r.p + isz
        for _ in range(n):
            out.append(self.read_struct(r, sn, None, depth, None))
        r.p = end
        return out

    def read_elem(self, r, t, depth, size):
        tn = t[0]
        if tn == 'StructProperty':
            return self.read_struct(r, self.struct_name(t), None, depth, None)
        if tn == 'ByteProperty':
            en = t[1][0][0] if t[1] else 'None'
            if en == 'None':
                return r.u8()
            return self.fname(r)
        if tn == 'BoolProperty':
            return bool(r.u8())
        return self.read_value(r, t, size, depth)

    def read_softpath(self, r):
        if self.softpaths:
            i = r.i32()
            return self.softpaths[i] if 0 <= i < len(self.softpaths) else f'<soft#{i}>'
        pk = self.fname(r); an = self.fname(r); sub = r.fstring()
        return f'{pk}.{an}' + (f':{sub}' if sub else '')

    def read_text(self, r):
        flags = r.u32()
        ht = struct.unpack('<b', r.raw(1))[0]
        if ht == -1:
            has = r.i32()
            return r.fstring() if has else ''
        if ht == 0:
            ns = r.fstring(); key = r.fstring(); src = r.fstring()
            return src
        return {'_text_history': ht}

    def read_struct(self, r, sn, size, depth, native):
        lwc = self.ue5 >= 1004
        if sn in ('Vector', 'Vector3d') or (sn == 'Vector' and size == 24):
            if size == 12 or not lwc:
                return [round(r.f32(), 4) for _ in range(3)]
            return [round(r.f64(), 4) for _ in range(3)]
        if sn in ('Vector_NetQuantize', 'Vector_NetQuantize10', 'Vector_NetQuantize100', 'Vector_NetQuantizeNormal'):
            return [round(r.f64(), 4) for _ in range(3)] if lwc else [round(r.f32(), 4) for _ in range(3)]
        if sn in ('Vector3f',): return [round(r.f32(), 4) for _ in range(3)]
        if sn in ('Rotator', 'Rotator3d'):
            if size == 12 or not lwc:
                return {'P': round(r.f32(), 4), 'Y': round(r.f32(), 4), 'R': round(r.f32(), 4)}
            return {'P': round(r.f64(), 4), 'Y': round(r.f64(), 4), 'R': round(r.f64(), 4)}
        if sn == 'Rotator3f': return {'P': round(r.f32(), 4), 'Y': round(r.f32(), 4), 'R': round(r.f32(), 4)}
        if sn in ('Quat', 'Quat4d'):
            if size == 16 or not lwc:
                return [round(r.f32(), 5) for _ in range(4)]
            return [round(r.f64(), 5) for _ in range(4)]
        if sn == 'Quat4f': return [round(r.f32(), 5) for _ in range(4)]
        if sn == 'Vector2D':
            if size == 8 or not lwc:
                return [round(r.f32(), 4) for _ in range(2)]
            return [round(r.f64(), 4) for _ in range(2)]
        if sn == 'Vector2f': return [round(r.f32(), 4) for _ in range(2)]
        if sn in ('Vector4',):
            return [round(r.f64(), 4) for _ in range(4)] if (lwc and size != 16) else [round(r.f32(), 4) for _ in range(4)]
        if sn == 'LinearColor': return [round(r.f32(), 4) for _ in range(4)]
        if sn == 'Color': return list(r.raw(4))
        if sn == 'Guid': return r.raw(16).hex()
        if sn == 'IntPoint': return [r.i32(), r.i32()]
        if sn == 'IntVector': return [r.i32(), r.i32(), r.i32()]
        if sn == 'FrameNumber': return r.i32()
        if sn in ('SoftObjectPath', 'SoftClassPath'): return {'soft': self.read_softpath(r)}
        if sn == 'GameplayTagContainer':
            n = r.i32()
            if n < 0 or n > 10000: raise ValueError('bad tag container')
            return {'tags': [self.fname(r) for _ in range(n)]}
        if sn == 'PerPlatformFloat':
            cooked = r.u32(); v = round(r.f32(), 5)
            if not cooked:
                n = r.i32()
                for _ in range(n): self.fname(r); r.f32()
            return v
        if sn == 'PerPlatformInt':
            cooked = r.u32(); v = r.i32()
            if not cooked:
                n = r.i32()
                for _ in range(n): self.fname(r); r.i32()
            return v
        if sn == 'PerPlatformBool':
            cooked = r.u32(); v = bool(r.u32())
            if not cooked:
                n = r.i32()
                for _ in range(n): self.fname(r); r.u32()
            return v
        if sn == 'Box':
            if lwc and size != 25:
                v = [round(r.f64(), 3) for _ in range(6)]
            else:
                v = [round(r.f32(), 3) for _ in range(6)]
            r.u8(); return v
        if sn == 'RichCurveKey':
            r.u8(); r.u8(); r.u8()
            tm = r.f32(); val = r.f32(); r.raw(4 * 4)
            return [round(tm, 4), round(val, 4)]
        if sn == 'SimpleCurveKey':
            return [round(r.f32(), 4), round(r.f32(), 4)]
        if native and size is not None:
            return {'_native': sn, 'size': size}
        if depth > 12:
            if size is not None:
                return {'_depth': sn}
            raise ValueError('depth')
        end = r.p + size if size is not None else len(self.d)
        v = self.read_tags(r, end, depth + 1)
        return v

    def export_props(self, i, depth=0):
        e = self.exports[i]
        if self.class_of(e['class_index']) == 'RigVMLink':
            # URigVMLink::Serialize writes two FStrings, not tagged properties.
            r = R(self.d, e['serial_offset'])
            try:
                return {'SourcePinPath': r.fstring(), 'TargetPinPath': r.fstring()}
            except Exception as ex:
                return {'_error': str(ex)[:120]}
        start = e['serial_offset'] + (e['script_start'] or 0)
        end = e['serial_offset'] + (e['script_end'] if e['script_end'] else e['serial_size'])
        last_err = None
        for skip in (0, 1, 2):
            try:
                r = R(self.d, start + skip)
                props = self.read_tags(r, end, depth, top=True)
                return props
            except Exception as ex:
                last_err = ex
        return {'_error': str(last_err)[:120]}

    def summary(self, with_props=True, prop_filter=None):
        exps = []
        for i, e in enumerate(self.exports):
            item = {'name': e['name'], 'class': self.class_of(e['class_index']),
                    'outer': self.obj_path(e['outer']), 'super': self.obj_path(e['super_index']),
                    'template': self.obj_path(e['template_index'])}
            if with_props and (prop_filter is None or prop_filter(item)):
                item['props'] = self.export_props(i)
            exps.append(item)
        imps = []
        for i, im in enumerate(self.imports):
            imps.append({'path': self.obj_path(-(i + 1)), 'class': im['class'], 'class_package': im['class_package']})
        return {'file': self.path.replace(os.sep, '/'), 'package': self.package_name, 'ue5': self.ue5,
                'names': self.names, 'imports': imps, 'exports': exps, 'softpaths': self.softpaths}


if __name__ == '__main__':
    p = Package(sys.argv[1])
    json.dump(p.summary(), sys.stdout, indent=1, default=str)
