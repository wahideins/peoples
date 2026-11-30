from .yolo_detector import YOLODetector

def create_detector(config):
    return YOLODetector(
        model_path=config.model, device=config.device, confidence=config.confidence,
        image_size=config.image_size, person_class_id=config.person_class_id
    )
