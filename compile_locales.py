"""Generate and compile Marathi (mr) and Hindi (hi) Django .po/.mo files without requiring GNU gettext."""

import os
import struct

TRANSLATIONS = {
    'mr': {
        'Home': 'मुख्यपृष्ठ',
        'Explore': 'वस्तू पहा',
        'Explore Donations': 'दान वस्तू पहा',
        'Donate': 'दान करा',
        'Donate an Item': 'वस्तू दान करा',
        'Request': 'विनंती',
        'Request an Item': 'वस्तूची विनंती करा',
        'Impact': 'प्रभाव',
        'How It Works': 'हे कसे कार्य करते',
        'About': 'आमच्याबद्दल',
        'About Youth For Change': 'युथ फॉर चेंज बद्दल',
        'Contact': 'संपर्क',
        'Contact Us': 'आमच्याशी संपर्क साधा',
        'Dashboard': 'डॅशबोर्ड',
        'My Dashboard': 'माझा डॅशबोर्ड',
        'Notifications': 'सूचना',
        'Volunteer': 'स्वयंसेवक',
        'Login': 'लॉगिन',
        'Register': 'नोंदणी करा',
        'Create Account': 'खाते तयार करा',
        'Logout': 'लॉगआउट',
        'Edit Profile': 'प्रोफाइल संपादित करा',
        'Verification': 'पडताळणी',
        'Find What You Need': 'तुम्हाला हवे ते शोधा',
        'Submit Donation': 'दान सबमिट करा',
        'Submit Request': 'विनंती सबमिट करा',
        'Save Changes': 'बदल जतन करा',
        'Cancel': 'रद्द करा',
        'Language': 'भाषा',
        'Pending Approval': 'मंजुरीच्या प्रतीक्षेत',
        'Approved': 'मंजूर',
        'Completed': 'पूर्ण',
        'Rejected': 'नाकारले',
    },
    'hi': {
        'Home': 'होम',
        'Explore': 'दान देखें',
        'Explore Donations': 'दान वस्तुएं देखें',
        'Donate': 'दान करें',
        'Donate an Item': 'वस्तु दान करें',
        'Request': 'अनुरोध',
        'Request an Item': 'वस्तु का अनुरोध करें',
        'Impact': 'प्रभाव',
        'How It Works': 'यह कैसे काम करता है',
        'About': 'हमारे बारे में',
        'About Youth For Change': 'यूथ फॉर चेंज के बारे में',
        'Contact': 'संपर्क',
        'Contact Us': 'हमसे संपर्क करें',
        'Dashboard': 'डैशबोर्ड',
        'My Dashboard': 'मेरा डैशबोर्ड',
        'Notifications': 'सूचनाएं',
        'Volunteer': 'स्वयंसेवक',
        'Login': 'लॉगिन',
        'Register': 'पंजीकरण करें',
        'Create Account': 'खाता बनाएं',
        'Logout': 'लॉगआउट',
        'Edit Profile': 'प्रोफ़ाइल संपादित करें',
        'Verification': 'सत्यापन',
        'Find What You Need': 'अपनी ज़रूरत की चीज़ खोजें',
        'Submit Donation': 'दान सबमिट करें',
        'Submit Request': 'अनुरोध सबमिट करें',
        'Save Changes': 'बदलाव सहेजें',
        'Cancel': 'रद्द करें',
        'Language': 'भाषा',
        'Pending Approval': 'स्वीकृति की प्रतीक्षा में',
        'Approved': 'स्वीकृत',
        'Completed': 'पूर्ण',
        'Rejected': 'अस्वीकृत',
    },
}


def write_po(path, lang, mapping):
    lines = [
        'msgid ""',
        'msgstr ""',
        '"Project-Id-Version: YFC ShareCare 3.0\\n"',
        f'"Language: {lang}\\n"',
        '"MIME-Version: 1.0\\n"',
        '"Content-Type: text/plain; charset=UTF-8\\n"',
        '"Content-Transfer-Encoding: 8bit\\n"',
        '',
    ]
    for k, v in mapping.items():
        lines.append(f'msgid "{k}"')
        lines.append(f'msgstr "{v}"')
        lines.append('')
    with open(path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))


def write_mo(path, lang, mapping):
    header = (
        f'Project-Id-Version: YFC ShareCare 3.0\n'
        f'Language: {lang}\n'
        f'MIME-Version: 1.0\n'
        f'Content-Type: text/plain; charset=UTF-8\n'
        f'Content-Transfer-Encoding: 8bit\n'
    )
    entries = {b'': header.encode('utf-8')}
    for k, v in mapping.items():
        entries[k.encode('utf-8')] = v.encode('utf-8')

    keys = sorted(entries.keys())
    offsets = []
    ids = b''
    strs = b''
    for k in keys:
        v = entries[k]
        offsets.append((len(ids), len(k), len(strs), len(v)))
        ids += k + b'\x00'
        strs += v + b'\x00'

    keystart = 7 * 4 + 16 * len(keys)
    valuestart = keystart + len(ids)
    koffsets = []
    voffsets = []
    for o1, l1, o2, l2 in offsets:
        koffsets += [l1, o1 + keystart]
        voffsets += [l2, o2 + valuestart]

    output = struct.pack('Iiiiiii', 0x950412DE, 0, len(keys), 7 * 4, 7 * 4 + 8 * len(keys), 0, 0)
    output += struct.pack(f'{len(koffsets)}i', *koffsets)
    output += struct.pack(f'{len(voffsets)}i', *voffsets)
    output += ids + strs

    with open(path, 'wb') as f:
        f.write(output)


def main():
    root = os.path.dirname(os.path.abspath(__file__))
    for lang, mapping in TRANSLATIONS.items():
        base = os.path.join(root, 'locale', lang, 'LC_MESSAGES')
        os.makedirs(base, exist_ok=True)
        write_po(os.path.join(base, 'django.po'), lang, mapping)
        write_mo(os.path.join(base, 'django.mo'), lang, mapping)
        print(f'Compiled {lang}: {len(mapping)} strings -> {base}')


if __name__ == '__main__':
    main()
