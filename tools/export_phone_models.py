"""
tools/export_phone_models.py - the models the Android app carries, and the pictures its tests use.

    pip install ultralytics onnx onnxslim onnxruntime transformers "litert-torch>=0.11.0" piper-tts
    python tools/export_phone_models.py

Writes to android/app/src/main/assets/ (not in git, made again by the GitHub build):
    yolov8s.onnx, coco.txt          objects, for ONNX Runtime, any picture size
    yolov8s.tflite, trial.png       the same for the graphics chip, and a photo to try it with
    yolov8n-oiv7.onnx, oiv7.txt     doors, stairs and other parts of a room
    way.onnx                        how far away each point of a picture is (Depth Anything V2 small, indoor metres,
                                    Apache 2.0), for walls and everything SENSE has no name for
    small.onnx                      keys, wallets and other small things (YOLOE-11S), for "do you see my keys"
    face and room models            the same files SENSE downloads on a computer
    eng.traineddata                 Tesseract's English
    speech/                         speech recognition: Silero VAD (MIT) for pauses, and the word pieces of the English
                                    and Hindi models. The models themselves the app fetches once (SpeechFiles.kt).
to android/app/libs/ the program that runs the speech models (sherpa-onnx, Apache 2.0)
and to android/app/src/androidTest/assets/ photos with what the original PyTorch model finds
in them, so the app's own picture code can be checked against it, and spoken questions.
"""
import hashlib
import json
import os
import random
import shutil
import sys
import tempfile
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "android", "app", "src", "main", "python"))
from phone_scan import THINGS  # noqa: E402
ASSETS = os.path.join(ROOT, "android", "app", "src", "main", "assets")
TEST_ASSETS = os.path.join(ROOT, "android", "app", "src", "androidTest", "assets")
SCORE = 0.45
W, H = 480, 640                     # the picture the app gives the models
READER = ("https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/eng.traineddata",
          "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2")
SMALL_THINGS = "https://github.com/ultralytics/assets/releases/download/v8.3.0/yoloe-11s-seg.pt"
SMALL_THINGS_SHA = "8e439445c87338b79d9ce21dec109f4621e26df67e94d26ea1a98c1e64dce3e3"
PHOTOS_SHA = "61e5e3028863d8ffc3b81d6a514603954889f0edd5e4b44c4ce60b2da99aeb8e"
LIBS = os.path.join(ROOT, "android", "app", "libs")
SHERPA = "https://github.com/k2-fsa/sherpa-onnx/releases/download/"
FACE = "https://huggingface.co/"
ENGLISH = FACE + "VocaHQ/sherpa-onnx-nemo-parakeet-tdt-ctc-110m-en-int8/resolve/43869f73831659dd8b0ccee617ee42474b7aa974/"
HINDI = FACE + "daxpatel235/sherpa-onnx-indicconformer-hi-ctc-int8/resolve/a8ffc1367991f55519533c4f83f5bc383a7a35a4/"
SPEECH = (
    (os.path.join(LIBS, "sherpa-onnx.aar"), SHERPA + "v1.13.8/sherpa-onnx-static-link-onnxruntime-1.13.8.aar",
     "b22c3fc1b6a45666d28892bb2f7694beeb77a8362d7ebd77c1a5431ec9435471"),
    (os.path.join(ASSETS, "speech", "vad.onnx"), SHERPA + "asr-models/silero_vad.onnx",
     "9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6"),
    (os.path.join(ASSETS, "speech", "en.txt"), ENGLISH + "tokens.txt",
     "450e56bd2f036fe5b6aa821865838cc5aa9d8b0106134ce9a9ba0664abe6cd10"),
    (os.path.join(ASSETS, "speech", "hi.txt"), HINDI + "tokens.txt",
     "152e58dc9469feb8f74fb006245616ad7cd91b3f7a5ace72ec53f970db10c981"),
)
QUESTIONS = {"en": ("What is in front of me?", "Where is my bottle?", "Read this.", "Take me to the kitchen.", "Help me."),
             "hi": ("मेरे सामने क्या है?", "मेरी बोतल कहाँ है?", "कुर्सी कितनी दूर है?", "मुझे रसोई ले चलो।", "मदद करो।")}
SPEAKERS = {"en": ("en_US-kusal-medium", "54090df5c0e0dfa85b00953aeaadad7dd1aec948"), "hi": ("hi_IN-rohan-medium", "fe149a55f4949f711d42bfca3e214d5c6c8d797b")}


def fetch(path, url, digest):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if not os.path.exists(path):
        with urllib.request.urlopen(url, timeout=120) as answer, open(path + ".part", "wb") as f:
            shutil.copyfileobj(answer, f)
        os.replace(path + ".part", path)
    with open(path, "rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != digest:
            raise SystemExit(f"{url}: checksum mismatch")


def spoken_questions(tmp):
    """The questions in a computer voice, 16 kHz, with a quiet moment before and after, as raw 16 bit sound."""
    import cv2
    import numpy as np
    from piper import PiperVoice, SynthesisConfig
    alike = SynthesisConfig(noise_scale=0.3, noise_w_scale=0.0)     # else the voice mumbles another word in each build
    for language, (speaker, revision) in SPEAKERS.items():
        base = f"{FACE}csukuangfj/vits-piper-{speaker}/resolve/{revision}/{speaker}.onnx"
        path = os.path.join(tmp, speaker + ".onnx")
        for end in ("", ".json"):
            urllib.request.urlretrieve(base + end, path + end)
        voice = PiperVoice.load(path)
        for i, text in enumerate(QUESTIONS[language]):
            sound = np.concatenate([c.audio_int16_array for c in voice.synthesize(text, syn_config=alike)]).astype(np.float32)
            short = cv2.resize(sound[None], (len(sound) * 16000 // voice.config.sample_rate, 1), interpolation=cv2.INTER_AREA)[0]
            noise = np.random.default_rng(i).normal(0, 60, 16000 + len(short) + 32000)
            noise[16000:16000 + len(short)] += short * 0.5
            noise.astype("<i2").tofile(os.path.join(TEST_ASSETS, f"{language}{i}.pcm"))
        with open(os.path.join(TEST_ASSETS, language + ".txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(QUESTIONS[language]))


def small_models():
    import face_id
    from mapping import fingerprint
    face_id.MODEL_DIR = ASSETS
    if not face_id.ensure_models(True) or not fingerprint.ensure_model(True, ASSETS):
        raise SystemExit("a face or room model is missing")
    data = urllib.request.urlopen(READER[0], timeout=60).read()
    if hashlib.sha256(data).hexdigest() != READER[1]:
        raise SystemExit("eng.traineddata: checksum mismatch")
    with open(os.path.join(ASSETS, "eng.traineddata"), "wb") as f:
        f.write(data)


def example_photos(tmp):
    """64 everyday photos (COCO128), as the app gives them to the models."""
    import cv2
    import numpy as np
    zipped = os.path.join(tmp, "coco128.zip")
    fetch(zipped, "https://github.com/ultralytics/assets/releases/download/v0.0.0/coco128.zip", PHOTOS_SHA)
    shutil.unpack_archive(zipped, tmp)
    paths = sorted(os.path.join(d, f) for d, _, files in os.walk(os.path.join(tmp, "coco128")) for f in files if f.endswith(".jpg"))
    for path in random.Random(1).sample(paths, 64):
        photo = cv2.imread(path)
        k = min(W / photo.shape[1], H / photo.shape[0])
        photo = cv2.resize(photo, (round(photo.shape[1] * k), round(photo.shape[0] * k)))
        top, left = (H - photo.shape[0]) // 2, (W - photo.shape[1]) // 2
        whole = np.full((H, W, 3), 114, np.uint8)
        whole[top:top + photo.shape[0], left:left + photo.shape[1]] = photo
        yield (whole[..., ::-1].transpose(2, 0, 1)[None] / 255).astype(np.float32)


def half_size(made, path):
    """Weights of 16 bits instead of 32, which is what the graphics chip calculates with anyway. 45 -> 23 MB."""
    from litert_quantizer import qtyping, quantizer
    model = quantizer.Quantizer(made)
    model.add_weight_only_config(regex=".*", operation_name=qtyping.TFLOperationName.ALL_SUPPORTED, num_bits=16,
                                 algorithm_key=quantizer.AlgorithmName.FLOAT_CASTING)
    with open(path, "wb") as f:
        f.write(model.quantize().quantized_model)


def whole_numbers(model, to, photos):
    """Stores the model in 8 bit numbers: a quarter of the size and faster on a phone. The last steps stay exact.
    yolov8s on COCO128: mAP50 0.760 instead of 0.776."""
    import onnx
    from onnxruntime.quantization import CalibrationDataReader, QuantFormat, QuantType, quantize_static
    from onnxruntime.quantization.shape_inference import quant_pre_process

    class Examples(CalibrationDataReader):
        def __init__(self):
            self.rest = iter(photos)

        def get_next(self):
            photo = next(self.rest, None)
            return None if photo is None else {"images": photo}
    quant_pre_process(model, model + ".ready", skip_symbolic_shape=True)
    exact = [n.name for n in onnx.load(model + ".ready").graph.node if "/model.22/" in n.name and
             ("/dfl" in n.name or not ("cv2" in n.name or "cv3" in n.name) or ".2/Conv" in n.name)]
    quantize_static(model + ".ready", to, Examples(), quant_format=QuantFormat.QDQ, per_channel=True,
                    activation_type=QuantType.QUInt8, weight_type=QuantType.QInt8, nodes_to_exclude=exact)


DEPTH = FACE + "depth-anything/Depth-Anything-V2-Metric-Indoor-Small-hf/resolve/8078d68a9c75a972131914f6afd0c1723be0da7f/"
DEPTH_SHA = "e990eb82fbf11b05b7813261196a2b841bdcf5a05f64396724a8987fa90504a3"
DEPTH_W, DEPTH_H = 252, 336


def small_weights(model, to):
    """Store a model with the weights of its convolutions in 8 bit numbers. They are unpacked when it is loaded, so it
    calculates as before."""
    import numpy as np
    import onnx
    from onnx import helper, numpy_helper
    small = onnx.load(model)
    graph, unpack = small.graph, []
    weights = {i.name: i for i in graph.initializer}
    for node in graph.node:
        weight = weights.pop(node.input[1], None) if node.op_type in ("Conv", "ConvTranspose") else None
        if weight is None or weight.data_type != onnx.TensorProto.FLOAT:
            continue
        a, axis, name = numpy_helper.to_array(weight), int(node.op_type != "Conv"), weight.name
        scale = np.maximum(np.abs(a).max(axis=tuple(k for k in range(a.ndim) if k != axis)), 1e-9) / 127
        whole_numbers = np.clip(np.round(a / scale.reshape([-1 if k == axis else 1 for k in range(a.ndim)])), -127, 127)
        graph.initializer.remove(weight)
        graph.initializer.extend(numpy_helper.from_array(v, name + end) for v, end in (
            (whole_numbers.astype(np.int8), "_q"), (scale.astype(np.float32), "_s"), (np.zeros(len(scale), np.int8), "_z")))
        unpack.append(helper.make_node("DequantizeLinear", [name + "_q", name + "_s", name + "_z"], [name], axis=axis))
    for node in unpack:
        graph.node.insert(0, node)
    onnx.save(small, to)


def depth_model(tmp, to):
    """The depth model for one picture size, its weights in 8 bit numbers: 99 -> 27 MB. On 645 rooms of NYU Depth V2 its
    distances are as good as the original's (81 instead of 80 millimetres wrong for each metre)."""
    import torch
    from onnxruntime.quantization import QuantType, quantize_dynamic
    from transformers import DepthAnythingForDepthEstimation
    folder = os.path.join(tmp, "depth")
    fetch(os.path.join(folder, "model.safetensors"), DEPTH + "model.safetensors", DEPTH_SHA)
    urllib.request.urlretrieve(DEPTH + "config.json", os.path.join(folder, "config.json"))
    model, loaded = DepthAnythingForDepthEstimation.from_pretrained(folder, output_loading_info=True)
    if any(loaded.values()):
        raise SystemExit(f"the depth model did not load completely: {loaded}")

    class Metres(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.model = model.eval()

        def forward(self, picture):
            return self.model(pixel_values=picture).predicted_depth
    whole, part = os.path.join(tmp, "whole.onnx"), os.path.join(tmp, "part.onnx")
    torch.onnx.export(Metres(), (torch.zeros(1, 3, DEPTH_H, DEPTH_W),), whole, input_names=["picture"],
                      output_names=["metres"], opset_version=17, dynamo=False)
    quantize_dynamic(whole, part, weight_type=QuantType.QInt8, op_types_to_quantize=["MatMul"], per_channel=True)
    small_weights(part, to)


def small_things(tmp, to):
    """The model that finds keys, wallets and other small things: YOLOE-11S, told by small_things.json what the 15 things
    of phone_scan.py look like. Out come, for each of 8400 places, a box (middle, width, height) and a score for each thing."""
    import base64
    import numpy as np
    import torch
    from ultralytics import YOLOE
    with open(os.path.join(ROOT, "tools", "small_things.json"), encoding="utf-8") as f:
        taught = json.load(f)
    names = taught["things"]
    directions = np.frombuffer(base64.b64decode(taught["directions"]), "<f2").reshape(len(names), -1)
    weights = os.path.join(tmp, "yoloe-11s-seg.pt")
    fetch(weights, SMALL_THINGS, SMALL_THINGS_SHA)
    net = YOLOE(weights).model.float().eval()
    things = torch.from_numpy(directions.astype(np.float32))[None]
    net.set_classes([f"{name} {i}" for i, name in enumerate(names)], things)
    head = net.model[-1]
    head.fuse(things)
    net.fuse()
    with torch.no_grad():
        for scores in head.cv3:
            scores[-1].bias += torch.tensor(taught["offsets"])
    head.export, head.format = True, "onnx"

    class Boxes(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.net = net

        def forward(self, picture):
            found = self.net(picture)[0]                            # boxes, scores, and outlines nobody needs
            scores = [found[:, [4 + i for i, name in enumerate(names) if name == thing]].amax(1, keepdim=True) for thing in THINGS]
            return torch.cat([found[:, :4], *scores], 1)
    whole = os.path.join(tmp, "small.onnx")
    torch.onnx.export(Boxes(), (torch.zeros(1, 3, 640, 640),), whole, input_names=["picture"], output_names=["found"],
                      opset_version=17, dynamo=False)
    small_weights(whole, to)


def depth_example(model, photo):
    """What the depth model says about a photo, for the app's test: the photo and the metres of its points."""
    import cv2
    import numpy as np
    import onnxruntime
    picture = cv2.resize(cv2.imread(photo), (DEPTH_W, DEPTH_H), interpolation=cv2.INTER_AREA)
    cv2.imwrite(os.path.join(TEST_ASSETS, "depth.png"), picture)
    x = (picture[..., ::-1].astype(np.float32) / 255 - (0.485, 0.456, 0.406)) / (0.229, 0.224, 0.225)
    metres = onnxruntime.InferenceSession(model).run(None, {"picture": x.transpose(2, 0, 1)[None].astype(np.float32)})[0]
    metres.astype("<f4").tofile(os.path.join(TEST_ASSETS, "depth.f32"))


def small_example(model, photo):
    """A photo as phone_scan.py hands it over, and how sure the model is of each thing in it."""
    import cv2
    import numpy as np
    import onnxruntime
    from phone_scan import parts
    picture = parts(cv2.imread(photo))[0][0]
    cv2.imwrite(os.path.join(TEST_ASSETS, "small.png"), picture)
    x = (picture[..., ::-1].astype(np.float32) / 255).transpose(2, 0, 1)[None]
    found = onnxruntime.InferenceSession(model).run(None, {"picture": x})[0][0]
    with open(os.path.join(TEST_ASSETS, "small.json"), "w", encoding="utf-8") as f:
        json.dump({name: float(found[4 + i].max()) for i, name in enumerate(THINGS)}, f, indent=1)


def camera_pictures(people):
    """What the phone's camera would see in the tests: two people, a street, a medicine and a shop's UPI code."""
    import cv2
    import numpy as np
    from ocr.tests import fake_notes
    from ocr.tests.helpers import scene
    w, h = 720, 960
    made = {}
    for name, path in people.items():
        photo = cv2.imread(path)
        finder = cv2.FaceDetectorYN.create(os.path.join(ASSETS, "face_detection_yunet_2023mar.onnx"), "",
                                           (photo.shape[1], photo.shape[0]), 0.8)
        x, y, fw = max(finder.detect(photo)[1], key=lambda f: f[2] * f[3])[:3]
        side = fw * 2.6                                         # someone standing close by
        left, top = x + fw / 2 - side / 2, y - fw * 0.8
        fit = cv2.getAffineTransform(np.float32([[left, top], [left + side, top], [left, top + side * h / w]]),
                                     np.float32([[0, 0], [w, 0], [0, h]]))
        made[name] = cv2.warpAffine(photo, fit, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    made["street"] = cv2.resize(cv2.imread(people["other"]), (w, h), interpolation=cv2.INTER_AREA)
    made["medicine"] = scene(["DOLO 650 TABLETS", "EXP 08/2031"], w=w, h=h, scale=0.9)
    code = cv2.resize(cv2.imread(os.path.join(ROOT, "android", "tests", "payment_code.png")), None, fx=8, fy=8,
                      interpolation=cv2.INTER_NEAREST)
    made["shop"] = scene([], w=w, h=h)
    made["shop"][300:300 + code.shape[0], 200:200 + code.shape[1]] = code
    code = cv2.imread(os.path.join(ROOT, "android", "tests", "shop_code.png"))       # one that names no amount
    made["open_shop"] = scene([], w=w, h=h)
    made["open_shop"][300:300 + code.shape[0], 200:200 + code.shape[1]] = code
    note = cv2.resize(fake_notes.note_frame(500, "front", note_w=1150, seed=500), (w, w * 9 // 16),
                      interpolation=cv2.INTER_AREA)
    made["note"] = scene([], w=w, h=h)
    made["note"][280:280 + note.shape[0]] = note
    for name, picture in made.items():
        cv2.imwrite(os.path.join(TEST_ASSETS, name + ".png"), picture)


def main():
    import cv2
    from ultralytics import YOLO
    from ultralytics.utils import ASSETS as PHOTOS

    os.makedirs(ASSETS, exist_ok=True)
    os.makedirs(TEST_ASSETS, exist_ok=True)
    small_models()
    for file in SPEECH:
        fetch(*file)
    with tempfile.TemporaryDirectory() as tmp:
        spoken_questions(tmp)
        photos = list(example_photos(tmp))
        for name, classes in (("yolov8s", "coco.txt"), ("yolov8n-oiv7", "oiv7.txt")):
            weights = os.path.join(tmp, name + ".pt")
            if os.path.exists(os.path.join(ROOT, name + ".pt")):
                shutil.copy(os.path.join(ROOT, name + ".pt"), weights)
            model = YOLO(weights)                              # downloads it when it is not in the repository
            made = str(model.export(format="onnx", imgsz=640, dynamic=True))
            whole_numbers(made, os.path.join(ASSETS, name + ".onnx"), photos)
            if name == "yolov8s":
                half_size(str(YOLO(weights).export(format="litert", imgsz=(H, W))), os.path.join(ASSETS, name + ".tflite"))
            with open(os.path.join(ASSETS, classes), "w", encoding="utf-8") as f:
                f.write("\n".join(model.names[i] for i in range(len(model.names))) + "\n")

        way = os.path.join(ASSETS, "way.onnx")
        depth_model(tmp, way)
        small_things(tmp, os.path.join(ASSETS, "small.onnx"))
        small_example(os.path.join(ASSETS, "small.onnx"), str(PHOTOS / "zidane.jpg"))
        depth_example(way, str(PHOTOS / "bus.jpg"))
    photo = cv2.resize(cv2.imread(str(PHOTOS / "bus.jpg")), (W, H), interpolation=cv2.INTER_AREA)
    model = YOLO(os.path.join(ROOT, "yolov8s.pt"))
    found = model.predict(photo, imgsz=(H, W), conf=SCORE, verbose=False)[0].boxes
    cv2.imwrite(os.path.join(TEST_ASSETS, "photo.png"), photo)
    cv2.imwrite(os.path.join(ASSETS, "trial.png"), photo)
    camera_pictures({"asha": str(PHOTOS / "zidane.jpg"), "other": str(PHOTOS / "bus.jpg")})
    with open(os.path.join(TEST_ASSETS, "expected.json"), "w", encoding="utf-8") as f:
        json.dump([{"name": model.names[int(c)], "score": float(s), "box": [float(v) for v in b]}
                   for c, s, b in zip(found.cls, found.conf, found.xyxy)], f, indent=1)
    for folder in (ASSETS, TEST_ASSETS):
        for where, _, names in os.walk(folder):
            for name in sorted(names):
                print(f"{os.path.getsize(os.path.join(where, name)) / 1e6:7.1f} MB  {name}")


if __name__ == "__main__":
    main()
