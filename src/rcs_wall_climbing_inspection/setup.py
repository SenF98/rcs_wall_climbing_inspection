from setuptools import find_packages, setup

from rcs_wall_climbing_inspection.version import __version__

package_name = "rcs_wall_climbing_inspection"

setup(
    name=package_name,
    version=__version__,
    packages=find_packages(),
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/" + package_name]),
        ("share/" + package_name, ["package.xml"]),
    ],
    install_requires=[
        "setuptools",
        "fastapi>=0.115,<1",
        "jsonschema>=3.2,<4",
        "pydantic>=2,<3",
        "PyYAML",
        "SQLAlchemy>=2.0,<3",
    ],
    extras_require={
        "test": [
            "pytest",
            "pytest-asyncio>=0.21,<1",
            "httpx>=0.27,<1",
        ]
    },
    zip_safe=True,
    maintainer="HIT Robot",
    maintainer_email="hitrobot@hitrobot.com",
    description="Wall-climbing coverage-path project application for RCS.",
    license="Apache-2.0",
    entry_points={
        "console_scripts": [
            "rcs_wall_climbing_inspection = rcs_wall_climbing_inspection.main:main",
        ],
    },
)
