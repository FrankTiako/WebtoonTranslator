"""Application des traductions sur une page (sans OCR ni IA).

Partagé par le pipeline et par l'éditeur de bulles.
"""

from pathlib import Path

import cv2
from PIL import Image

from core.image_io import DEFAULT_IMAGE_QUALITY, save_image


def build_render_items(items, groups, translations, sizes=None):
    """translations : {gid: texte} ; sizes : {gid: taille de police imposée}.

    Seuls les groupes traduits sont renvoyés : le reste n'est ni masqué
    ni redessiné.
    """
    sizes = sizes or {}
    items_by_id = {item["id"]: item for item in items}
    render_items = []

    for group in groups:

        text = translations.get(group["gid"])

        if not text:
            continue

        fragments = sorted(
            (items_by_id[item_id] for item_id in group["item_ids"]),
            key=lambda item: item.get("reading_order", item.get("id", 0))
        )

        for position, fragment in enumerate(fragments):

            entry = dict(fragment)
            entry["linguistic_group_id"] = group["gid"]
            entry["group_translated_text"] = text
            entry["translated_text"] = text if position == 0 else ""
            entry["linguistic_bounds"] = dict(group["bounds"])
            entry["status"] = "translated"

            if sizes.get(group["gid"]):
                entry["font_size_override"] = int(sizes[group["gid"]])

            render_items.append(entry)

    return render_items


def render_page(
    image_path,
    render_items,
    output_path,
    mask_generator,
    text_renderer,
    quality=DEFAULT_IMAGE_QUALITY,
    check_cancel=None
):
    """Efface le texte d'origine, pose la traduction, écrit output_path."""
    image_path = Path(image_path)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Rien à remplacer : l'image est conservée telle quelle
    if not render_items:

        with Image.open(image_path) as image:
            save_image(image.convert("RGB"), output_path, quality)

        return output_path

    original_bgr, mask = mask_generator.generate_mask(image_path, render_items)

    if mask.any():
        cleaned_bgr = cv2.inpaint(original_bgr, mask, 1, cv2.INPAINT_TELEA)
    else:
        cleaned_bgr = original_bgr

    if check_cancel:
        check_cancel()

    text_renderer.render(
        Image.fromarray(cv2.cvtColor(cleaned_bgr, cv2.COLOR_BGR2RGB)),
        render_items,
        output_path,
        original_image_path=Image.fromarray(
            cv2.cvtColor(original_bgr, cv2.COLOR_BGR2RGB)
        ),
        quality=quality
    )

    return output_path
