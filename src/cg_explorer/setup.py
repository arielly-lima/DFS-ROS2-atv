from setuptools import find_packages, setup


setup(
    name="cg_explorer",
    version="0.1.0",
    packages=find_packages(exclude=["test"]),
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/cg_explorer"]),
        ("share/cg_explorer", ["package.xml"]),
    ],
    install_requires=["setuptools"],
    extras_require={"test": ["pytest"]},
    zip_safe=True,
    maintainer="Arielly",
    maintainer_email="maria.lima@sou.inteli.edu.br",
    description="Mapeamento local e exploração de labirintos com DFS.",
    license="MIT",
    entry_points={"console_scripts": ["dfs = cg_explorer.node:main"]},
)
