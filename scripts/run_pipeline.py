import argparse
from app.pipeline.connectors import list_images
from app.services.dedupe_service import run_dedupe


def main():
    parser = argparse.ArgumentParser(description='Run DocuVision pipeline on folder')
    parser.add_argument('--input', '-i', required=True, help='input image folder')
    args = parser.parse_args()

    images = list_images(args.input)
    print(f"Found {len(images)} images")

    groups = run_dedupe(images)
    print("Deduplication groups:")
    for idx, group in enumerate(groups, start=1):
        print(f"  group {idx}: {group}")


if __name__ == '__main__':
    main()
